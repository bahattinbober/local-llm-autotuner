# Phase 1 Öğrenme Raporu

Tarih: 2026-12-29. Sayılar, ILLUSTRATIVE yazmıyorsa kendi ölçümümüzdür.

**Tek cümlede:** Kısa bağlamda kazanan ayar uzun bağlamda da kazandı; ama aradaki fark
%7'den %36–59'a büyüdü.

## Ana kavramlar, üç seviyede

### Prefill ve decode
1. **Sezgi:** Prefill soruyu okumak, decode cevabı kelime kelime yazmaktır.
2. **Teknik:** Prefill token'ları toplu işler. Decode her adımda bir token üretir ve
   ağırlıklarla birlikte KV cache'i yeniden okur.
3. **Projemizde:** A profilinde 8192 token'ın okunması ~3,5–3,8 s sürdü (~2.240
   token/s). Yazma hızı ise ~75 token/s idi.

### KV cache ve bağlam derinliği
1. **Sezgi:** Her yeni kelimeyi yazmadan önce bütün notlarına göz atıyorsun.
2. **Teknik:** Okunan KV verisi derinlikle doğrusal büyür.
3. **Projemizde:** A'da token başına süre 9,8 → 11,5 → 13,4 ms oldu. Neredeyse düz bir
   çizgi: beklenen yavaşlama, cliff değil.

### Flash attention
1. **Sezgi:** Dev bir tabloyu kâğıda dökmek yerine parça parça hesaplayıp yalnızca
   sonucu yazmak.
2. **Teknik:** Attention skor matrisinin tamamını bellekte tutmadan, işlemi tek bir
   birleşik kernel'de yapar. Matematiksel hedef aynıdır.
3. **Projemizde:** Kapalı olduğunda compute buffer 83 MiB'dan 577 MiB'a çıktı ve
   fark derinlikle büyüdü. Nedenin yalnızca bu olduğunu henüz kanıtlamadık.

### GPU offloading
1. **Sezgi:** Tezgâha sığmayan malzemeyi alt kattaki depodan taşımak.
2. **Teknik:** Bazı katmanlar ve KV cache'in bir bölümü sistem RAM'inden işlenir.
3. **Projemizde:** 13 katmanı GPU dışında bırakmak ~0,7–0,8 GiB kazandırdı, decode'u
   3,6–6,2 kat yavaşlattı. Model zaten sığıyorsa kötü bir takas.

### Dedicated ve shared GPU belleği
1. **Sezgi:** Kendi masan ve koridordaki ortak masa.
2. **Teknik:** Dedicated kartın VRAM'idir. Shared, GPU'nun kullandığı sistem
   RAM'idir ve daha yavaştır.
3. **Projemizde:** Shared en çok 0,05 GiB oldu. Taşma yoktu; yani bellek baskısını
   test etmiş olmadık.

### Warm-up ve ölçüm gürültüsü
1. **Sezgi:** Soğuk motorun ilk kilometresinden yakıt tüketimi hesaplanmaz.
2. **Teknik:** İlk istekler shader hazırlığı gibi tek seferlik işler içerebilir.
3. **Projemizde:** 512 token prefill ikinci blokta %33–59 daha hızlıydı. Kısa warm-up
   yetmemiş olabilir; kesin nedeni bilmiyoruz.

### Backend ve confounder
- **Backend**, modeli belirli bir donanım arayüzüyle çalıştıran katmandır. Vulkan
  kütüphanesinin yolunu vermeden motor GPU'yu görmüyordu.
- **Confounder**, asıl değişkenle birlikte değişen başka bir etkendir. A ile B'nin
  komutlarında flash attention'ın yanında `--fit` de farklıydı.

## Kullandığımız matematik

**1. Decode hızı** = 1000 × (N − 1) / süre(ms). N üretilen token sayısı. İlk token
prefill'den gelir, yani 128 token için 127 adım vardır. *Örnek:* A, 512, blok 1:
127 adım ve 100,7 token/s, yaklaşık 1.261 ms. Motorun kendi hesabıyla karşılaştırdık;
aynı çıktı. *Sınırı:* ortalamadır, tek tek gecikmeleri göstermez.

**2. Prefill hızı** = prompt token / prefill süresi. *Örnek:* 8192 / 3,841 s = 2.133
token/s. *Sınırı:* tüm prompt'un ortalaması; son bölümün hızı değil.

**3. Göreli üstünlük** Δ = (a − b) / min(a, b). *Örnek:* 8192'de, blok 1:
(74,86 − 47,01) / 47,01 = %59. *Neden:* taraflar yer değişince yalnızca işaret değişir.
Süre için küçük olan iyi olduğundan önce 1/süre alınır.

**4. Ortalama ve standart sapma.** İki değer için s = |x₁ − x₂| / √2. *Örnek:* B, 8192:
ortalama 50,9; s = 7,8 / 1,414 ≈ 5,5. Değişim katsayısı (CV) = 5,5 / 50,9 ≈ %11. A'da
%0,1. *Sınırı:* iki değerle bu yalnızca kaba bir ipucudur.

**5. Drift** = iki blok arasındaki göreli değişim. %10'u aşan hücreleri güvenilmez
saydık. *Örnek:* A, 512 prefill: 2201 → 2986, +%36.

**6. Cliff oranı** κ = ölçülen süre / düz çizginin beklediği süre. *Örnek:* B, blok 1:
10,65 ms (512), 13,27 ms (4096). Eğim = 2,62 / 3584. 8192'de beklenen =
13,27 + 4096 × eğim ≈ 16,3 ms. Ölçülen 21,3 ms, κ ≈ 1,31. Eşik 1,5, yani cliff değil.
*Sınırı:* iki noktadan çizilen doğru, noktalardan biri bozuksa yanıltır.

**7. Regret** = 1 − (kısa testin seçtiği ayarın hızı / en iyi ayarın hızı). İkisi de A
olduğu için 1 − 74,8 / 74,8 = 0.

**8. KV cache** = 36 × 2 × 8 × 128 × 2 byte = 144 KiB/token; × 8448 = **1188 MiB**.
Motor da 1188,00 MiB bildirdi. Yalnızca standart full-attention modellerde geçerli.

**9. Attention skorları** (flash attention kapalı) ≈ 8448 × 512 × 32 × 4 byte = 528 MiB.
Compute buffer farkı 493 MiB çıktı: yakın, ama aynı değil.

## 12 soru

**1. Bu aşamada ne yaptık?**
Üç ayarı, üç bağlam derinliğinde, ikişer kez ölçtük. 18 ölçümün hepsi geçerliydi.

**2. Hangi teknik problemi çözmeye çalıştık?**
Kısa testin uzun kullanım için yanlış ayarı seçip seçmediğini anlamak.

**3. Bu problem neden ortaya çıkıyor?**
Ayarların sabit ve derinlikle büyüyen maliyetleri farklıdır. İki çizginin eğimi
farklıysa kesişebilirler. Bizde eğimler farklıydı, ama kısa bağlamda geride olan ayarın
eğimi de daha dikti; bu yüzden çizgiler kesişmedi, uzaklaştı.

**4. Hangi alternatifleri değerlendirdik?**
`llama-bench` (kapasiteyi derinlikle birlikte değiştiriyor), resmî paketi indirmek ve
altı profilli eski plan.

**5. Neden bu yöntemi seçtik?**
Sabit kapasite, indirme gerektirmemesi ve kısa süre. Bedeli az tekrar ve az profil.

**6. Hangi hatalarla karşılaştık?**
Motor GPU'yu listelemedi; iki test sonsuz döngüye girdi; harness uzun istek sırasında
süre ve telemetri sınırını denetlemiyordu; 512 token prefill ölçümü tutarsız çıktı.

**7. Nasıl analiz ettik ve çözdük?**
Backend yolunu verdik, testi düzelttik, bağımsız bir watchdog ekledik. Prefill
tutarsızlığını **çözmedik**; blokları karşılaştırarak fark ettik ve işaretledik.

**8. Nasıl doğruladık?**
Dosya hash'leri, logdaki GPU katmanı, dolu token sayısı, sıfır önbellek ve motorun kendi
hızıyla karşılaştırma. Sıralama iki blokta da aynıydı.

**9. Benzer problemler nerede çıkar?**
Veritabanı sorgu planlarında, JVM warm-up'ında, web yük testlerinde ve model eğitiminde
erken durdurmada.

**10. Hangi mülakat soruları çıkar?**
[PHASE_1_INTERVIEW_TR.md](PHASE_1_INTERVIEW_TR.md).

**11. Neleri açıklayabilmeliyim?**
Prefill/decode, KV cache'in neden yavaşlattığı, dedicated/shared bellek, offload takası,
warm-up, drift, confounder, tersinme ile cliff farkı, neden olumsuz sonucun da değerli
olduğu.

**12. Hangi belirsizlikler sürüyor?**
Bellek baskısı altında ne olduğu, birbirine yakın ayarların davranışı, B'nin 8192'deki
oynaklığı, sıcaklık ve saat hızı, flash attention'ın tek neden olup olmadığı.

## En önemli ders

Birinci bloktaki prefill verisine tek başına baksaydık üç profilde de "cliff bulduk"
diyebilirdik. İkinci blok bunu doğrulamadı. Tekrar ve ters sıra bizi yanlış bir
bulgudan korudu.
