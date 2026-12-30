# Phase 0 Öğrenme Raporu

Tarih: 2026-12-29. Bu aşamada **hiç benchmark çalıştırmadık**. Aşağıdaki bilgiler
sistem incelemesinden, kaynak okumadan ve hesaplamadan geliyor.

## Önce kendin dene

Cevaplara bakmadan yanıtlamaya çalış (cevaplar en sonda):

1. 8 GB VRAM'li bir kartta 6 GiB'lık model + KV cache neden yine de sığmayabilir?
2. Bir ayar 512 token'da %10 hızlı, 8192 token'da %10 yavaş. Hangisini seçersin?
3. Bir araç "decode 1,4 token/s'ye düştü" diyor. İlk neyi kontrol edersin?

---

## 1. Bu aşamada tam olarak ne yaptık?

- Klasörün boş ve başka bir repodan bağımsız olduğunu doğruladık.
- Donanımı ve yazılımı, sistemi değiştirmeden inceledik.
- 13 repoyu, 11 issue'yu ve ilgili makaleleri inceledik.
- Yanlışlanabilir bir hipotez yazdık ve ilk deneyi tasarladık.
- Kalıcı kuralları ve belgeleri oluşturduk.

## 2. Hangi teknik problemi çözmeye çalıştık?

**Sezgi.** 100 metre yarışını kazanan koşucu maratonu kazanmayabilir. Ayar bulan
araçların çoğu da zaman kazanmak için önce "kısa yarış" yaptırır, yani kısa
bağlamla ölçer. Kısa yarışın galibi uzun bağlamda hâlâ en iyi mi?

**Teknik ifade.** Buna *ranking reversal* (sıralama tersinmesi) diyoruz. Phase 0'da
bunu çözmedik. Problemin var olup olmadığını dürüstçe test edecek zemini kurduk.

## 3. Bu problem neden ortaya çıkıyor?

LLM iki farklı iş yapar:

- **Prefill (prompt processing):** Girdinin tamamını toplu işler. Genellikle işlem
  gücüyle sınırlıdır.
- **Decode (generation):** Token'ları tek tek üretir. Genellikle bellek bant
  genişliğiyle sınırlıdır, çünkü her token için ağırlıkların okunması gerekir.

Model, önceki token'ların Key ve Value vektörlerini **KV cache**'te saklar. Bağlam
uzadıkça cache büyür: hem yer kaplar hem de her token'da daha çok veri okunur.

### Matematik 1: KV cache boyutu

*Sezgi:* Her token, her katmanda bir "not kâğıdı" bırakır.

```
token başına byte = L × 2 × H × D × B
```

| Sembol | Anlamı | Qwen3 4B |
|---|---|---|
| L | Katman sayısı | 36 |
| 2 | Key ve Value | 2 |
| H | KV head sayısı | 8 |
| D | Head boyutu | 128 |
| B | Değer başına byte (f16) | 2 |

36 × 2 × 8 × 128 × 2 = 147.456 byte = **144 KiB/token**.
8192 token için 144 KiB × 8192 = **1,125 GiB**.

*Bizi nasıl etkiledi?* Ağırlıklarla birlikte 4B model 8K'da 3,45 GiB, 8B model
5,99 GiB tutuyor. İlk deney için güvenli olan 4B'yi seçtik. Ama 4B VRAM baskısı
yaratmayacağı için bu soruyu cevaplayamaz.

*Sınırı:* Compute buffer ve sürücü payı dahil değil. Hibrit modellerde (örneğin
yerel `qwen3.5:4b`) formül doğrudan geçerli değil.

### Matematik 2: Normal yavaşlama mı, cliff mi?

*Sezgi:* Çantaya her gün bir kitap eklersen yavaş yavaş yorulursun; bu normal. Bir
gün çanta yırtılırsa bu cliff'tir.

Token başına süre `t(d) ≈ α + β·d`. `α` ağırlıkları okumanın sabit maliyeti, `β` her
ek bağlam token'ının maliyeti, `d` dolu bağlam derinliği.

`κ = ölçülen süre / çizginin tahmin ettiği süre`. κ ≥ 1,5 ise cliff diyoruz.

Örnek (**ILLUSTRATIVE**): 512'de 20 ms, 2048'de 23 ms ise 4096'da yaklaşık 27 ms
bekleriz. 29 ms ölçersek κ ≈ 1,07 (normal), 54 ms ölçersek κ = 2,0 (cliff).

*Sınırı:* 1,5 eşiği bizim seçimimiz. Az noktayla çizilen doğru da kırılgandır.

## 4. Hangi alternatif yöntemleri değerlendirebilirdik?

- Doğrudan bir tuner yazmak (hızlı görünür, ama zaten var).
- Hazır bir tuner'ı AMD için uyarlamak (yararlı, araştırma değeri sınırlı).
- Ölçüm yerine performans modeli kurmak (AIConfigurator yaklaşımı).
- Runtime'ı değiştirmek (Norn yaklaşımı; çok daha derin iş).

## 5. Neden bu yöntemi tercih ettik?

Çünkü problem yoksa algoritma da gereksizdir. **Trade-off:** hemen gösterecek kodumuz
yok; karşılığında haftalarca yanlış şeyi inşa etme riskini azaltıyoruz. "Tersinme
yok" sonucu bile yayımlanabilir bir ölçümdür.

İki tersinmeyi ayırdık:

- **Type F:** Ayar belleğe sığmaz olur. Formül çoğunlukla tahmin eder.
- **Type P:** İkisi de sığar ama hız sırası değişir. Yeni bir yöntemi ancak bu
  gerekçelendirir.

## 6. Karşılaştığımız hatalar ve engeller nelerdi?

1. WSL araç kontrolü ilk seferde boş döndü.
2. Windows'un `AdapterRAM` alanı VRAM'i yaklaşık 4 GiB gösterdi.
3. "WA-Tuner" adlı çalışmayı bulamadık.
4. Fikrimizin büyük bölümünün daha önce yapıldığını gördük.
5. `llama-bench` derinlikle birlikte bağlam kapasitesini de büyütüyor.

## 7. Bunları nasıl analiz ettik ve çözdük?

1. `$t` değişkenini WSL'den önce dıştaki kabuk işliyordu. Betiği standart girdiden
   gönderdik.
2. Alan 32 bit olduğu için büyük değeri taşıyamıyor. Sürücünün 64 bit kayıt değerini
   kullandık (7,95 GiB); Vulkan heap boyutu da aynı.
3. İki web araması, arXiv ve GitHub sorgusu yaptık. UNVERIFIED yazdık ve atıf
   yapmadık.
4. Gizlemedik; araştırma sorusunu daralttık.
5. Kaynak kodda `n_ctx = n_prompt + n_gen + n_depth` satırını gördük. Plana sabit
   kapasiteli ayrı bir aşama ekledik. **Henüz çözülmedi, yalnızca planlandı.**

## 8. Çözümün çalıştığını nasıl doğruladık?

- VRAM'i iki bağımsız kaynaktan okuduk: sürücü kaydı ve Vulkan.
- Model bilgisini isimden değil GGUF başlığından aldık. `qwen3:4b` etiketinin aslında
  "Thinking 2507" sürümü olduğunu böyle öğrendik.
- En yakın rakibin README'siyle yetinmeyip ilgili kodunu okuduk.
- **Doğrulamadıklarımız:** inference, hız, gerçek bellek kullanımı ve hipotez.

## 9. Benzer problemler nerede çıkar?

- **Veritabanı:** Küçük tabloda hızlı sorgu planı büyük tabloda yavaş kalabilir.
- **Model eğitimi:** İlk epoch'ta iyi görünen hyperparameter sonda kaybedebilir.
- **Web servisleri:** 10 kullanıcıyla iyi çalışan ayar 10.000'de çökebilir.
- **Derleyici ve GPU kernel seçimi:** En iyi kernel girdi boyutuna göre değişir.

## 10. Mülakat soruları

**S1. Prefill ve decode neden ayrı ölçülür?**
Darboğazları farklıdır: prefill genellikle işlem, decode genellikle bellek bant
genişliği sınırlıdır. Tek bir ortalama hangisinin bozulduğunu gizler.

**S2. KV cache boyutunu nasıl hesaplarsın?**
Katman × 2 × KV head × head boyutu × değer başına byte × token. GQA, KV head sayısını
azaltarak bu maliyeti düşürür. Qwen3 4B'de f16 ile 144 KiB/token çıkar.

**S3. Successive halving nedir, ne zaman yanılır?**
Çok adayı ucuza dener, iyileri pahalı teste taşır. Ucuz testin sıralaması pahalı testi
temsil etmiyorsa doğru adayı erkenden eler. Hyperband bunu farklı başlangıç bütçeleri
kullanarak yumuşatır.

**S4. Context capacity ile populated depth farkı nedir?**
Capacity ayrılan yer, depth gerçekten dolu kısımdır. 32K ayırıp 500 token
kullanabilirsin. #30695'te aynı build yalnızca büyük `-c` ile yavaşlamıştı.

**S5. GPU %92 meşgul görünüyor. Verimli mi çalışıyor?**
Belli olmaz. Utilization, GPU'nun iş yaptığı zamanı gösterir; işin verimini değil.
#33270'te GPU ~%92 meşgulken bant genişliğinin ~%25'inin kullanıldığı bildirildi.

**S6. Aynı process içindeki 10 tekrar neden 10 bağımsız örnek değildir?**
Aynı bellek yerleşimini, sıcaklığı ve başlangıç durumunu paylaşırlar. Belirsizliği
olduğundan küçük gösterirler. Bağımsız tekrar için yeni process gerekir.

**S7. Isınmanın sonucu bozmasını nasıl önlersin?**
Sırayı tersine çevirir veya rastgeleleştiririm, baseline'ı sonda tekrar ölçerim,
sıcaklık ve saat hızını kaydederim. Bizde son ikisi henüz ölçülemiyor.

**S8. Hipotezin yanlış çıkarsa ne yaparsın?**
Kararı önceden yazarım. Bizde tablo hazır: tersinme yoksa bellek baskısı yaratan bir
modelle bir kez daha test edip yön değiştiriyoruz.

## 11. Hangi kavramları açıklayabilmelisin?

Prefill ve decode; KV cache ve boyutu; dedicated ve shared VRAM; capacity ve depth;
quantization; GPU offload; microbatch; multi-fidelity search; ranking reversal; cliff;
regret; confounder; null hypothesis; ön kayıt (pre-registration).

**Uygulama:** `qwen3:8b` için 16K'daki f16 KV boyutunu kendin hesapla ve
`ENVIRONMENT_INVENTORY.md` ile karşılaştır. Sonra q8_0 (değer başına 34/32 byte) ile
tekrarla.

## 12. Eksikler, yanlış varsayımlar, açık problemler

**Yanlış çıkan varsayımlar:** Disk 512 GB değil 1 TB. "8 GB VRAM"in masaüstü açıkken
yaklaşık 7 GiB'ı kullanılabilir. Genel yaklaşım sandığımız kadar özgün değil.

**Bilinmeyenler:** Bu GPU'da gerçek hız, GPU sıcaklığı ve saat hızı, model dosyasının
llama.cpp ile açılıp açılmadığı, tersinmenin var olup olmadığı.

**Eksik iş:** Makalelerin çoğunun yalnızca özetini okuduk. LLMSYS-HPOBench ve Norn
tam okunmalı.

---

## Baştaki soruların cevapları

1. Masaüstü ve uygulamalar VRAM kullanır (bizde boşta 0,94 GiB). Ayrıca compute buffer
   gerekir. 6 GiB, yaklaşık 7 GiB'lık gerçek alanda dar bir pay bırakır.
2. Kullanıma bağlı. Uzun belge ve kod işlerinde ikincisini, kısa sohbette birincisini
   seçersin. Önce gerçek bağlam dağılımını bilmek gerekir.
3. Sürenin prefill'i içerip içermediğini. #27623'te 25× cliff iddiasında, görünen
   çöküşün prefill içeren metrikten geldiği anlaşıldı ve sonuç yeniden üretilemedi.
