# Phase 1B Recovery Öğrenme Raporu

İlk bölüm 2026-12-29'da deneyden **önce** yazıldı; sayıları durdurulan deneyden, 1A'dan ve
58 saniyelik boşta ölçümden geliyor. Deneyin öğrettikleri sondaki **Deney sonrası**
bölümünde.

## Kavramlar

- **Fiziksel kapasite ve güvenlik sınırı:** Kart 7,95 GiB'lık bir otopark; 6,5 GiB bizim
  çizdiğimiz çizgi. Çizgiyi geçtik, otopark dolmadı.
- **Tahmin doğruyken neden başarısız olduk?** Yalnızca kendi aracımızı ölçtük. Yer,
  başkalarının araçları yüzünden bitti: biz 5,29, diğerleri 1,22 GiB.
- **Dış bellek neden önemli?** VRAM paylaşılır. Boşta bile 58 saniyede 0,17 GiB oynadı.
- **Tahmin hatası ve güvenlik payı:** Hata, tahminin gerçekten ne kadar saptığıdır ve
  sonradan ölçülür. Pay, bilmediklerimiz için önceden ayrılan yerdir.
- **Statik ve dinamik ayırma:** KV cache başta tek seferde ayrılır (statik). Masaüstünün
  kullanımı çalışırken değişir (dinamik). Statik kısmı hesaplamak, dinamik kısmı
  gözlemlemek gerekir.
- **Admission control:** İşi başlatmadan önce "sığar mı?" diye sormak. Watchdog ise iş
  başladıktan sonra korur. İkisi birbirinin yerine geçmez.
- **Ölçüm belirsizliği:** Sayaç yaklaşık 1,4 saniyede bir okunuyor; aradaki tepeler
  kaçabilir. Process sayaçları da kart toplamıyla tutmuyor (3,12'ye karşı 1,05 GiB).
- **Eşiği yükseltmek neden çözüm değil?** Hata bütçedeydi. 7,2 GiB sınırında da aynı
  bütçe hatası yapılabilir; üstelik fiziksel sınıra daha yakın.
- **Ayrılan ve yerleşik bellek:** Buffer ayırmak rezervasyondur. Verinin o anda VRAM'de
  olup olmadığına sürücü ve Windows karar verir.
- **%1,3 neden abartılmamalı?** Tek process, tek kapasite, derin prompt yok. Compute
  buffer'da hata 41 MiB (%44) idi; toplamda küçük görünmesinin nedeni ağırlıkların büyük
  ve kesin olması.

## Hesaplar, adım adım

**1. Eski pay** = 6,5 − 5,36 (tahmin) − 1,1 (izin verilen dış kullanım) = **0,04 GiB**.
Gözlenen artış 0,245 GiB: payın yaklaşık 6 katı.

**2. KV cache, 2304 token** = 144 KiB × 2304 / 1024 = **324 MiB**. (4352 için 612.)

**3. Process tahmini** = 4643,78 + 324 + 92,26 + 96 = 5156 MiB; / 1024 = **5,035 GiB**.

**4. Pay** = 0,245 (sonradan gelebilecek artış) + ~0,10 (kendi hatamız ve kaçan tepeler)
≈ **0,35 GiB**. Boşta kullanım ayrı terimdir; aynı belirsizliği bilerek iki kez saymıyoruz.

**5. Kabul kuralı, şu anki makine** = 5,035 + 1,233 + 0,35 = **6,618 > 6,5** → ret.
- İzin verilen en yüksek boşta kullanım = 6,5 − 5,035 − 0,35 = **1,115 GiB**.
- Medyan (1,062) ile hesaplasaydık kabul çıkardı. Bu yüzden en yüksek değeri kullanıyoruz.

*Sınırı:* 0,245 az sayıda gözlemin en büyüğüdür; daha büyüğü olabilir. Kural riski
azaltır, sıfırlamaz.

## 12 soru

1. **Ne yaptık?** Durmanın nedenini inceledik, boşta VRAM'i ölçtük, kabul kuralı ve küçük
   bir deney hazırladık.
2. **Hangi problem?** Değişken bir ortamda işin sığıp sığmayacağına önceden karar vermek.
3. **Neden ortaya çıkar?** VRAM, denetlemediğimiz programlarla paylaşılır.
4. **Alternatifler?** Sınırı yükseltmek, kısmi offload, daha küçük model, medyan kullanan
   gevşek kural.
5. **Neden bu yöntem?** Sınıra dokunmuyor ve ret durumunda hiçbir şey yüklemiyor.
6. **Hatalar?** Küçük pay ve tek anlık okumaya güvenen başlangıç eşiği.
7. **Nasıl analiz ettik?** 1A'daki 7 yüklemeyle karşılaştırdık (en çok +0,08 GiB) ve
   boşta ölçüm yaptık. Hangi programın neden olduğunu bulamadık.
8. **Nasıl doğruladık?** 30 test, 1A analizinin aynı kalması ve kuralın bugünkü koşulu
   gerçekten reddetmesi. Kuralın gerçek deneyi koruduğu henüz görülmedi.
9. **Benzer yerler?** Kubernetes requests/limits, veritabanı bağlantı havuzu, bulutta
   paylaşılan GPU.
10. **Mülakat soruları?** Aşağıda.
11. **Neleri açıklayabilmeliyim?** Bütçe hesabı, admission control ile watchdog farkı,
    pay ile hata farkı.
12. **Belirsizlikler?** Artışın kaynağı, daha uzun sürede oynama, 8B'nin hızı ve asıl
    hipotez.

## Mülakat soruları

**1. Admission control ile watchdog farkı nedir?** Biri başlamadan reddeder, diğeri
çalışırken durdurur. Bizde watchdog çalıştı ama admission zayıftı; 20 saniyelik iş boşa
gitti. *Yaygın yanlış:* "Biri varsa diğeri gereksiz."

**2. Neden medyan değil maksimum?** Sınırı ortalama değil tepe aşar. Medyan 1,062 kabul,
maksimum 1,233 ret veriyordu. *Devam:* Maksimumun dezavantajı nedir? (Tek bir sıçrama
gereksiz ret üretebilir.)

**3. Güvenlik payını nasıl seçersin?** Gözlenen oynama ve tahmin hatasından başlar, daha
çok veriyle güncellerim. Büyük pay güvenilirlik kazandırır, kapasite kaybettirir.

**4. Hata oranın %1,3. Modelin iyi mi?** Tek gözlemle bilemem. Bileşenlere bakarım: kesin
bilinen ağırlıklar toplam hatayı gizliyor.

**5. Ölçüm kaynakların çelişirse ne yaparsın?** Tutarlı olanı karar için kullanır, diğerini
ipucu olarak kaydederim. Process sayaçlarını bu yüzden karar kuralına almadık.

**Önce kendin dene**
- Boşta tepe 0,95 GiB ise 2304 kapasite kabul edilir mi? *(5,035 + 0,95 + 0,35 = 6,335:
  evet.)*
- Aynı koşulda 4352? *(5,316 + 0,95 + 0,35 = 6,616: hayır.)*

# Deney sonrası (2026-12-30)

27/27 geçerli ölçüm; tersinme ve cliff yok.

## Kavramlar

- **Microbatch nedir?** Prompt'u okurken GPU'ya bir seferde verilen token sayısı. Kitabı
  128'er veya 512'şer kelimelik parçalarla okumak gibi: içerik aynı, parça sayısı farklı.
- **Decode neden etkilenmedi?** Üretimde her adımda tek token işlenir, parça boyutu devreye
  girmez. Fark en çok %1,4.
- **Prefill neden az etkilendi?** 128'lik parçalar %4–8 daha yavaş. 256 ile 512 arasında
  belirgin fark yok; daha büyük parça artık kazandırmıyor.
- **Compute buffer:** 22,57 → 45,13 → 90,26 MiB. Microbatch iki katına çıkınca o da iki
  katına çıkıyor.
- **İstatistiksel tutarlılık ve pratik önem:** U128'in prefill kaybı her blokta görüldü,
  yani büyük olasılıkla gerçek. Ama %10 eşiğinin altında, yani karar değiştirmiyor.
- **Negatif sonuç ne söyler?** "Bu koşullarda görülmedi" der, "hiçbir yerde yok" demez.

## Hesap: toplam süre neden yer değiştirdi?

Toplam süre = prompt / prefill hızı + (üretilen − 1) / decode hızı. "− 1", ilk token
prompt'un sonunda hazır olduğu için.

| | Prefill | Decode | Toplam |
|---|---|---|---|
| U128, 512 token | 512 / 2191 = 0,234 s | 127 / 57,90 = 2,193 s | 2,427 s |
| U512, 512 token | 512 / 2310 = 0,222 s | 127 / 57,39 = 2,213 s | 2,435 s |
| U128, 2048 token | 2048 / 2138 = 0,958 s | 127 / 55,57 = 2,285 s | 3,243 s |
| U512, 2048 token | 2048 / 2295 = 0,892 s | 127 / 55,14 = 2,303 s | 3,195 s |

Kısa prompt'ta decode ağır basar ve U128 çok az öndedir. Uzun prompt'ta prefill'in payı
büyür ve U512 öne geçer. Aradığımız mekanizmanın minik bir örneği bu, ama fark yalnızca
%1,5. *Sınırı:* 2048'den uzun prompt'lara genellenemez.

## 12 soruya ek yanıtlar

- **Ne yaptık? (1)** Kabul kuralından geçip üç microbatch boyutunu üç derinlikte ölçtük.
- **Engeller? (6–7)** AMD sürücüsü değişmişti. Dosya hash'leri bunu göstermez; sürümü ayrıca
  karşılaştırınca gördük. VRAM sayacı 43 örnekte hiç değişmeyince donmuş olabileceğini
  düşündük ve boş bir pencere açarak çalıştığını doğruladık.
- **Nasıl doğruladık? (8)** Token sayıları, katman sayısı, kapasite ve cache durumu her
  istekte denetlendi. Bloklar arası oynama en çok %4,1.
- **Belirsizlikler? (12)** Bellek sınırı sorusu açık. Kabul kuralı zorlanmadı: dış kullanım
  yalnızca 0,025 GiB oynadı. Yüklemeden sonraki ilk isteğin neden yavaş olduğu bilinmiyor.

## Ek mülakat soruları

**6. Deney başarıyla bitti. Güvenlik kuralın doğrulandı mı?** Hayır. Makine sakindi; kural
olmasa da geçerdi. Bir korumayı doğrulamak için onu zorlayan bir durum gerekir.

**7. İki deney arasında sürücü değişti. Sonuçları karşılaştırır mısın?** Aynı oturumdaki
profilleri evet, eski deneyle hayır. Fark sürücüden de gelebilir.

**8. İlk isteğin hızını ölçen bir tuner neden yanılır?** Bizde ilk istek ~29, ikincisi ~57
token/s verdi. İlk istek ısınmayı ölçer. *Yaygın yanlış:* "Ortalamasını alırız."

**Önce kendin dene**
- 2304 yerine 1152 kapasite seçseydik KV cache kaç MiB olurdu? *(144 × 1152 / 1024 = 162.)*
- %7,5'lik tutarlı bir fark aday tersinme sayılır mı? *(Hayır: eşik %10 ve işaret de
  değişmeli.)*
