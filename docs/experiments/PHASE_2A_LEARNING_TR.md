# Phase 2A Öğrenme Raporu

**ÖLÇÜM** yazan sayılar gerçek kayıtlarımızdan gelir. **ILLUSTRATIVE** yazanlar uydurma
öğretici örnektir.

## Terimler
- **VRAM:** Ekran kartının kendi belleği. Bizde 8144 MiB.
- **Buffer:** Programın ayırdığı bellek parçası.
- **KV cache:** Modelin okuduğu token'ları hatırlamak için tuttuğu bellek.
- **Overhead:** Buffer'ların dışında sürücünün harcadığı bellek.
- **Admission control:** Bir işi başlatmadan önce "sığar mı?" diye karar vermek.
- **Budget (bütçe):** Windows'un bir programa "şu kadarını kullan" önerisi.
- **WDDM:** Windows'un ekran kartını programlar arasında paylaştıran sürücü modeli.
- **Spill (taşma):** Verinin VRAM yerine yavaş sistem RAM'ine yerleşmesi.
- **Offload:** Model katmanlarını GPU'ya yerleştirmek. Kısmi offload'da bir bölümü CPU'da kalır.

## 1. Ne yaptık?
Eski sonuçları ham veriden doğruladık, beş aracın kaynak kodunun ilgili bölümlerini ve
makaleleri okuduk, bir algoritma tasarladık ve onu **yapmamaya** karar verdik. Bu sırada
daha somut bir soru bulduk.

## 2. Neden yaptık?
Kod yazmadan önce "bu zaten var mı ve işe yarar mı?" diye sormak, haftalar sürecek gereksiz
işi önler. Özgün hipotezimiz iki deneyde destek bulmadığı için yeni bir yöne ihtiyaç vardı.

## 3. Nasıl yaptık?
1. README'ye değil, koda baktık. `adaptive_memory.py` dosyasının adı "öğrenen" bir sistem
   düşündürüyor; içinde sabit paylar var.
2. Motor loglarındaki "boş VRAM" değerini Windows sayacıyla yan yana koyduk.
3. Tasarladığımız kuralı eski kayıtlar üzerinde elle denedik.

## 4. Hangi alternatifler vardı, neden seçmedik?

| Alternatif | Neden değil? |
|---|---|
| Algoritmayı hemen yazmak | Parçaları zaten var, kazanç küçük, sınayacak veri yok |
| Bağımsız kütüphane | `--fit`'in kopyası olurdu |
| Hemen llama.cpp'ye düzeltme göndermek | Benzer bir PR'a itiraz edilmişti; önce kanıt gerekir |
| Projeyi bitirmek | Ucuza sınanabilir somut bir soru bulduk |

## 5. Bu bilgiyi nerede kullanırız?
- Kubernetes'te pod'lara bellek sınırı verirken.
- Veritabanı veya JVM bellek ayarında.
- "Boş kaynak" bildiren her API'de: **bu sayı kimin açısından ve ne zaman ölçüldü?**

## 6. Hangi teknik problemlerle karşılaştık?
- Boş VRAM değeri diğer programlara tepki vermiyordu.
- "Overhead 96 MiB" varsayımımız kısmi offload'da tutmadı: 335 ve 539 MiB (ÖLÇÜM).
- Veri sayısı çok görünüyordu, ama bağımsız değildi.

## 7. Temel nedenleri neydi?
- Vulkan'ın kullanım değeri yalnızca **soran programı** gösterir. Bütçe de Windows'un
  önerisidir ve esas olarak bellek baskısı altında uygulanır.
- Tek tür ayardan çıkan sabiti her ayara genellemiştik.
- Aynı oturumdaki 10 process, 10 ayrı gün değildir. Aynı sakin makineyi 10 kez ölçtük.

## 8. Ne çözüldü, ne çözülmedi?
**Çözüldü:** eski sonuçların doğrulanması, yön kararı, sürücü kaydı eksiğinin tespiti.
**Çözülmedi:** bütçenin 1,2 GiB üstündeki davranışı, 1B'deki artışın kaynağı, taşmanın
bizim kartta ne kadar yavaşlatacağı, harness'e sürücü kaydının eklenmesi.

## 9. Yanlış karar alsaydık ne olurdu?
Algoritmayı yazsaydık sakin günlerde güzel sonuç verirdi. Sonra bir oyun açılınca, tam
gerektiği anda yanılırdı. Kayıtlarımız bunu gösteriyor: 1A'dan öğrenen kural, 1B'de sınırı
aşan çalıştırmaya "evet" derdi.

## Matematik, adım adım

### A. Boş VRAM hesabı
**Sezgi:** Otoparkta boş yer sayarken yalnızca kendi arabanıza bakarsanız, hep aynı sayıyı
bulursunuz.

- Bildirilen (ÖLÇÜM): 7275 MiB, hep aynı.
- Sayaca göre gerçek boş yer: 8144 − 1150 = **6994 MiB** (Chrome açıkken, ÖLÇÜM).
- Fark: 7275 − 6994 = 281 MiB. Küçük, çünkü `--fit` ayrıca 1024 MiB pay bırakıyor.

**Ne zaman sorun olur?** `--fit` en çok 7270 − 1024 = 6246 MiB buffer kullanır. ~100 MiB
overhead ile 6346. Kalan: 8144 − 6346 ≈ **1800 MiB**. Diğer programlar bunu aşarsa kart taşar.
ILLUSTRATIVE: bir oyun 3000 MiB kullansaydı toplam 9346 olur, kapasite 1200 MiB aşılırdı.
*Sınırı:* bütçenin o noktada da sabit kaldığını varsayıyor; bunu bilmiyoruz.

### B. Kabul kuralı
**Sezgi:** Valiz + olası hediyeler + tartının hatası ≤ uçak sınırı.

U = M + E₀ + m. M: motor buffer'ları, E₀: şu an dışarıda kullanılan, m: pay.

1B (ÖLÇÜM): M = 5348, E₀ = 1036 MiB. Bütçe 6656 MiB (6,5 GiB).
- 1A'dan öğrenilen pay 167: 5348 + 1036 + 167 = **6551** → kabul. Gerçekleşen 6669 → **aşım**.
- Sabit pay 454: 5348 + 1036 + 454 = **6838** → ret. Doğru karar, ama bu payı 1B'yi
  gördükten **sonra** seçtik. Geçmişi bilerek sınava girmek gibi; başarı sayılmaz.

### C. Quantile (yüzdelik değer)
**Sezgi:** 100 günün 95'inde yeten şemsiye boyu. Bunu söylemek için yeterince gün görmelisiniz.

k = ⌈(n + 1)(1 − α)⌉. n: gözlem sayısı, α: kabul edilen hata oranı, k: sıralı listede
seçilecek sıra. ⌈ ⌉ yukarı yuvarlar.
- n = 16, α = 0,05: k = ⌈17 × 0,95⌉ = ⌈16,15⌉ = 17. Listede 17. eleman yok: **veri yetmiyor**.
- %95 için en az 19, %99 için 99 gözlem gerekir.

*Koşulu:* gözlemlerin sırası önemsiz olmalı (**exchangeability**, değiştirilebilirlik). Aynı
oturumun ölçümleri birbirine benzediği için bizde bu sağlanmıyor. **Conformal prediction**
bu fikre dayanan bir güvence yöntemidir; koşulu sağlanmazsa güvencesi de olmaz.

### D. Üç kuralı (rule of three)
n bağımsız denemede hiç hata görmediyseniz gerçek hata oranı yaklaşık 3/n'e kadar olabilir.
"%5'ten az" demek için 3 / 0,05 = **60** bağımsız oturum gerekir. Bizde 3 var.

### E. Kazancın değeri
454 − 285 = 169 MiB. Token başına 144 KiB: 169 × 1024 / 144 ≈ **1200 token**. Emek ve risk
için küçük bir kazanç.

## 10. Mülakat soruları

**1. API "7 GB boş" diyor. Güvenir misin?** Kimin açısından ve ne zaman ölçüldüğünü sorarım,
ikinci bir kaynakla karşılaştırırım. *Yaygın yanlış:* "API söylüyorsa doğrudur."

**2. Üç olay arasındaki fark nedir: riskli tahmin, bütçe aşımı, donanım hatası?** İlki
hesabımızın sonucu, ikincisi kendi çizgimizin geçilmesi, üçüncüsü gerçek arıza. 1B
ikincisiydi.

**3. 16 ölçümün var, neden istatistik yapmıyorsun?** 3 bağımsız oturumdan geliyor. Gerçek
örneklem büyüklüğü satır sayısı değildir.

**4. Veriyi neden rastgele bölmüyorsun?** Aynı oturumun parçaları hem eğitimde hem testte
olur ve sonuç olduğundan iyi görünür. Zamana ve oturuma göre bölerim.

**5. Admission control varken watchdog neden gerekli?** Kabulden sonra başka program
açılabilir. İlki başlangıcı, ikincisi çalışmayı korur.

**6. Neden kendi fikrini reddettin?** Benzerleri vardı, kazanç küçüktü ve tek önemli olayda
yanılıyordu. Ucuza sınanabilen daha dar bir soru buldum.

**7. Sürücü değişince eski ölçümler çöpe mi gider?** Hayır, ama ayrı grupta tutulur ve
sınanmadan yenisiyle birleştirilmez.

**Önce kendin dene**
- M = 5000, E₀ = 700, m = 454, bütçe 6656 ise kabul edilir mi? *(6154: evet.)* ILLUSTRATIVE.
- α = 0,10 için en az kaç gözlem gerekir? *(9: k = ⌈10 × 0,9⌉ = 9.)*
- Bütçe, 2000 MiB'lik artışta 1700 MiB düşerse ne yaparız? *(ρ = 0,85 ≥ 0,8: sorun yok, yön
  kapanır.)* ILLUSTRATIVE.

## 11. Bir AI Systems Engineer nasıl değerlendirirdi?
1. Önce ölçüm kaynağını sorgular, sonra model kurar.
2. En basit güçlü baseline'ı arar: burada sabit pay ve "görülen en yüksek değer".
3. Kazancı kullanıcı diline çevirir: 169 MiB = 1200 token.
4. Başlamadan durma kuralı yazar.
5. Bakımcıların itirazını okur; teknik olarak doğru bir düzeltme de reddedilebilir.

## 12. Ne öğrenmeliyiz?

| Konu | Bu projedeki karşılığı |
|---|---|
| İşletim sistemi bellek yönetimi | Bütçe, residency, taşma |
| Vulkan bellek türleri | Heap, device-local, host-visible |
| Olasılık: quantile, örneklem, bağımsızlık | Pay seçimi, 60 oturum hesabı |
| Deney tasarımı | Durma kuralı, kontrol ölçümü, veri sızıntısı |
| Kontrol sistemleri | Watchdog ve kabul kuralı |
| Büyük kod tabanı okuma | `fit.cpp`, `ggml-vulkan.cpp` |

Önerilen sıra: bellek yönetimi, quantile ve örneklem, Vulkan bellek türleri.
