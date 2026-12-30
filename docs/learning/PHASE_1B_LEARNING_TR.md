# Phase 1B Öğrenme Raporu

Tarih: 2026-12-29. **Deney smoke test sırasında güvenlik sınırında durdu; hız ölçümü
yok.** Buradaki dersler hazırlıktan ve gerçek bellek kayıtlarından geliyor. ILLUSTRATIVE
yazan sayılar uydurma örnektir.

**Tek cümlede:** Kendi belleğimizi %1,3 hatayla tahmin ettik, ama bizim dışımızdaki
0,24 GiB'lık artışı hesaba katmadığımız için sınırı 0,01 GiB aştık.

## Ana fikirler

- **İlk deney neden yetmedi?** Kartın 7,95 GiB'ının en çok 5,14'ü kullanıldı. Boş yolda
  trafik sıkışıklığını araştırmış olduk.
- **Büyük model neden yararlı?** Bellek payını gerçek bir iş yüküyle artırıyor. Ama hesap
  yükünü de artırıyor; 1A ile fark yalnızca bellekten gelmez.
- **Neden birbirine yakın profiller?** Bir ayar 4 kat yavaşsa sıralama zaten değişmez.
  Kesişme ancak yakın ayarlarda beklenir.
- **Neden tek değişken?** 1A'da A ile B arasında iki ayar farklıydı ve nedeni
  kanıtlayamadık. Şimdi yalnızca microbatch değişiyor.
- **Microbatch nedir?** Uzun prompt'un kaçar token'lık parçalarla işlendiği. Büyük parça
  GPU'yu daha verimli kullanabilir, ama daha büyük geçici buffer ister.
- **Warm-up neden önemli?** İlk isteğe tek seferlik hazırlık işleri karışabilir. 1A'daki
  oynaklığın nedeninin bu olduğu kanıtlanmadı.
- **A/A karşılaştırması nedir?** Aynı ayarı iki ayrı isimle ölçmek. Çıkan fark gerçek
  olamaz; ölçüm gürültüsüdür.
- **Bellek tahmini neden garanti değil?** Tahmin, ne kadar yer *ayrılacağını* söyler.
  Verinin o anda VRAM'de *durup durmadığına* sürücü ve Windows karar verir; başka
  programlar da yer kullanır.
- **Tersinme mi, gürültü mü?** Tersinme her blokta aynı yönde ve eşiğin üzerinde görülür.
  Yalnızca bir blokta görülen değişim gürültü adayıdır.
- **Kanıt hipotezle çelişirse?** Eşiği değiştirmeyiz. Sonucu yazar, kapsamını belirtir ve
  yönü yeniden değerlendiririz.

- **Güvenlik payı nedir?** Tahmin ile sınır arasında bırakılan boşluk. Yalnızca kendi
  hatanı değil, kontrol etmediğin her şeyin oynamasını da karşılamalı.
- **Durma neden başarı sayılır, ama sonuç sayılmaz?** Koruma görevini yaptı. Yine de
  hipotez hakkında hiçbir şey öğrenmedik; olumsuz sonuç bile değil, sonuç yok.

## Hesaplar

**KV cache** = katman × 2 × KV head × head boyutu × byte × kapasite
- Token başına: 36 × 2 × 8 × 128 × 2 = 147.456 byte = 144 KiB. (İlk 2: K ve V; son 2:
  f16'nın byte sayısı.)
- 4352 token: 612 MiB. 8448 token: 1188 MiB.
- 4B ile aynı çıkıyor, çünkü bu üç değer iki modelde eşit. Ağırlıklar ise iki kat büyük.

**Toplam VRAM** (kapasite 8448, microbatch 512)
= 4644 + 1188 + ~133 + ~96 + 1017 (masaüstü) = ~7078 MiB ≈ **6,91 GiB**
- 1A'nın 6,5 GiB sınırını aşıyor. Bunu model yüklemeden, hesapla bulduk.
- En zayıf parça compute buffer: 83 × 4096 / 2560 ≈ 133 varsayımı.

**Tahmin hatası** = (tahmin − gerçek) / gerçek = (5485 − 5416) / 5416 ≈ **+%1,3**
- Ağırlıklar ve KV cache tam tuttu. Compute buffer'ı 41 MiB fazla tahmin ettik: ölçekleme
  varsayımımız kabaydı.

**Güvenlik payı** = sınır − process tahmini − diğer programlar
- Planın izin verdiği en kötü durum: 6,5 − 5,36 − 1,1 = **0,04 GiB**.
- Gözlenen oynama: 1,224 − 0,979 = **0,245 GiB**, payın yaklaşık 6 katı.
- *Neden önemli:* pay, beklenen oynamadan küçükse deney şansa kalır.
- *Sınırı:* oynamayı 7 saniyelik tek bir kayıttan biliyoruz; daha büyük olabilir.

**Drift, üç blok** = en büyük / en küçük − 1. *ILLUSTRATIVE:* 50, 52, 56 → %12, hücre
güvenilmez.

## 12 soru

1. **Ne yaptık?** 8B modeli hazırladık, onaylanan deneyi başlattık ve güvenlik sınırında
   durduk.
2. **Hangi problem?** Bellek dolmaya yaklaşınca doğru ayarın değişip değişmediği. Henüz
   yanıtsız.
3. **Neden ortaya çıkar?** Ağırlık, KV cache, buffer'lar ve başka programlar aynı belleği
   paylaşır.
4. **Alternatifler?** Kısmi offload, KV'yi RAM'e almak, KV quantization veya sınırı
   yükseltmek.
5. **Neden bu yöntem?** Onaylanan sınır içinde kalıyordu ve tek değişken kullanıyordu.
6. **Hatalar?** Güvenlik payı oynamadan küçüktü. Hazırlıkta ayrıca profil sırası dengesizdi.
7. **Nasıl analiz ettik?** Toplam VRAM'den kendi process'imizi çıkardık; artışın bizim
   dışımızda olduğunu gördük. Hangi programdan geldiğini **kanıtlayamadık**. Sorun henüz
   çözülmedi; öneri, GPU programlarını kapatmak ve eşiği düşürmek.
8. **Nasıl doğruladık?** Motorun bildirdiği buffer'lar, Windows sayaçları ve zaman
   sıralı kayıtlar birbirini tutuyor. Sunucunun kapandığını ayrıca kontrol ettik.
9. **Benzer yerler?** Kubernetes bellek limitleri, paylaşılan GPU sunucuları, JVM heap'i ve
   mobil uygulamalarda arka plan belleği.
10. **Mülakat soruları?** Aşağıda.
11. **Neleri açıklayabilmeliyim?** KV hesabı, güvenlik payı, process ile kart toplamı
    farkı, INCONCLUSIVE ile NO-GO farkı, microbatch takası.
12. **Belirsizlikler?** 8B'nin hızı, derin prompt'larda bellek, artışın kaynağı ve asıl
    hipotez.

## Mülakat soruları

**1. 8B Q4 model 8 GB karta sığar mı, nasıl hesaplarsın?**
Ağırlık + KV cache + compute buffer + çalışma payı + diğer programlar. Bizde 4352
kapasitede process 5,29 GiB, kart toplamı 6,51 GiB oldu. *Yaygın yanlış:* yalnızca dosya
boyutuna bakmak. *Devam:* Kapasite iki katına çıkarsa ne değişir?

**2. Tahminin doğruydu, neden sınır yine de aşıldı?**
Tahmin yalnızca kendi process'imi kapsıyordu. Paylaşılan kaynakta başkalarının oynaması da
bütçeye girer. *Yaygın yanlış:* "Sınırı biraz yükseltirim." *Devam:* Payı nasıl seçersin?

**3. Güvenlik sınırına takılan deney başarısız hipotez midir?**
Hayır. Veri yoksa sonuç INCONCLUSIVE olur. NO-GO için hipotezi sınayan geçerli ölçüm
gerekir. *Devam:* Hangi durumda NO-GO yazardın?

**4. Neden otomatik tekrar denemedin?**
Kural önceden öyle yazıldı. Koşul değişmeden tekrar, geçene kadar zar atmaktır. *Devam:*
Tekrar için hangi koşulu değiştirirdin?

**5. Bellek artışının hangi programdan geldiğini nasıl bulursun?**
Process bazlı GPU bellek sayaçlarını zamanla kaydeder, sonra programları tek tek kapatarak
karşılaştırırım. *Yaygın yanlış:* "Chrome açıktı, demek ki Chrome."

**Önce kendin dene:**
- 6,5 GiB sınır ve 5,29 GiB process için 0,3 GiB pay istiyorsan, diğer programlar en çok
  ne kadar kullanabilir? *(Cevap: 0,91 GiB.)*
- Kapasite 4352'den 8448'e çıkarsa KV cache kaç MiB artar? *(Cevap: 576.)*
