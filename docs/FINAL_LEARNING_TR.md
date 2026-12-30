# Local LLM AutoTuner: Öğrenme Raporu

**ÖLÇÜM:** gerçek kayıt. **ILLUSTRATIVE:** uydurma öğretici sayı.

## Büyük resim
Dil modelini çalıştıran motorun (llama.cpp) çok sayıda ayarı var. Doğru ayar hem kartın
belleğine sığmalı hem de hızlı olmalı. AutoTuner şunu yapar:

`model + donanım → adaylar → sığar mı? → ölçüm → açıkça kötüleri ele → hedefe göre seç`

| Terim | Anlamı |
|---|---|
| **Token** | Metnin küçük parçası |
| **Prefill** | Modelin sorunuzu okuması |
| **Decode** | Yanıtı token token yazması |
| **KV cache** | Okunan token'ların hafızası; bağlamla büyür |
| **Microbatch** | Prompt'un GPU'ya kaçar token'lık parçalarla verildiği |
| **Offload** | Model katmanlarını GPU'ya koymak |
| **Baseline** | Karşılaştırmanın başlangıç noktası; bizde motorun kendi seçimi |
| **Flash attention** | Ara tabloyu bütün olarak saklamadan attention hesaplamak |

---

# Aşama 1: Araştırma ve ilk deneyler (Phase 0, 1A, 1B, Recovery)

**1. Ne yaptık?** Rakipleri inceledik ve "kısa metinde en iyi ayar, uzun metinde de en iyi
mi?" sorusunu ölçtük.

**2. Neden?** Cevap "hayır" olsaydı, kısa testle ayar seçen araçlar yanılıyor olurdu.

**3. Nasıl?** Her ayar ayrı süreçte, farklı sıralarla, tekrarlı ölçüldü. ÖLÇÜM: 1A'da 18,
Recovery'de 27 geçerli sonuç. 1B ise kendi bellek sınırımızda durdu, ölçüm vermedi.

**4. Alternatifler?** Yalnızca `llama-bench` kullanmak: bizim kurulumda yoktu ve bellek
koruması içermezdi. Sınırı yükseltmek: güvenlik kuralını sonuç almak için gevşetmek olurdu.

**5. Başka yerde?** Her performans testinde: sırayı değiştir, tekrarla, başarısızları sakla.

**Sonuç:** Sıralama değişmedi. Hipotez kapatıldı, ama çürütülmedi.

---

# Aşama 2: Yön arayışı ve VRAMGuard (Phase 2A, 2B)

**1. Ne yaptık?** Uyarlanabilir bellek payı tasarlayıp reddettik. Sonra Windows'un bildirdiği
boş belleği inceleyen araçlar yazdık.

**2. Neden?** ÖLÇÜM: diğer programların kullanımı yaklaşık 450 MiB değişirken motorun
bildirdiği boş VRAM hiç değişmedi.

**3. Nasıl?** C++ ile küçük okuyucu ve bellek tutucu, Python ile deney akışı.

**4. Alternatifler?** Güvenlik denetimini kapatmak veya kodu başka bir programdan çalıştırmak.
İkisini de yapmadık: güvenlik denetimini aşmak, deneyden daha büyük bir sorundur.

**5. Başka yerde?** İmzasız program dağıtacaksanız kod imzalama baştan planlanmalı.

**Donanım deneyi neden ertelendi?** Windows Smart App Control yeni derlenen imzasız test
programını engelledi. Bu bileşen ana ürün için gerekli değil; bir yan parçanın bütün projeyi
durdurmaması için ayrıldı ve UNVERIFIED olarak bırakıldı.

**Proje neden yön değiştirdi?** Araştırma soruları büyüyor, kullanılabilir ürün gecikiyordu.
Topladığımız veri ve güvenlik kodu ise bir AutoTuner için yeterince değerliydi.

---

# Aşama 3: AutoTuner MVP

**1. Ne yaptık?** Komut satırından kullanılan, kararını açıklayan bir araç.

**2. Neden?** Ölçümler tek başına işe yaramaz. Kullanıcının sorusu "hangi ayarı kullanayım?"

**3. Nasıl?** Aşağıdaki beş parçayla.

**4. Alternatifler?**

| Alternatif | Neden değil? |
|---|---|
| Her şeyi tek ağırlıklı puana indirmek | Hız/bellek takasını gizler |
| Bayesian optimization | 10 civarı aday için gereksiz karmaşık |
| Makine öğrenmesi modeli | 45 ölçümle güvenilir eğitilemez |
| Harness'i pakete taşımak | Eski deneylerin yolunu bozar |

**5. Başka yerde?** Aynı yapı veritabanı ayarı, derleyici bayrağı veya bulut makinesi seçiminde
de çalışır: kısıt, ölçüm, Pareto, hedef.

## 3.0 GGUF metadata (`autotuner/model.py`, `read_gguf`)

**Sezgi:** Kitabın tamamını okumadan içindekiler sayfasına bakmak.

GGUF dosyasının başında model bilgileri (katman sayısı, boyutlar) ve her tensor'un konumu
yazar. 5 GB'lık dosyanın yalnızca başını okuyup her katmanın kaç bayt olduğunu buluruz.
Dosya bozuk olabilir; bu yüzden okunan her uzunluk sınırlarla kontrol edilir.

## 3.1 Belleğe sığar mı? (`autotuner/memory.py`, `assess`)

**Sezgi:** Bagaja koymadan önce valizleri ölçmek.

ÖLÇÜM ile kontrol, `qwen3:8b`, bağlam 2304:

| Parça | Hesap (MiB) | Motorun logu |
|---|---|---|
| Ağırlıklar | 4643,8 | 4643,8 |
| KV cache | 324 | 324 |
| Hesaplama belleği | 90,2 | 90,3 |
| Sürücü payı | 150 | 53–150 arası gözlendi |

**KV cache hesabı:** 36 katman × 8 baş × 128 boyut × (2 + 2 bayt) = 147.456 bayt = 144 KiB/token.
2304 token × 144 KiB = **324 MiB**.

**Karar:** 5208 + diğer programlar 723 + pay 358 = 6289 ≤ 6656 MiB → sığar.
Bağlam 8192 olursa KV cache 1152 MiB olur; toplam 7123 → **ret**.

**Dürüst sınır:** Hesaplama belleği formülünü bu iki modele uydurduk. Aynı veride tutması
beklenir; başka modelde tutacağını göstermez. Bilinmeyen mimaride araç `NEEDS_MEASUREMENT` der.

## 3.2 Adaylar (`autotuner/candidates.py`, `generate` ve `problems`)
En çok 16 aday; ilki her zaman motorun varsayılanı. Kural örneği: V cache sıkıştırılmışsa
flash attention açık olmalı. Kural motorun kaynak kodundan geliyor.

```python
problems(Config(2048), model, 4096)   # ["context 2048 is below the required 4096", ...]
```

**Veri yapısı:** `Config` değişmez (`frozen`) bir dataclass. Aynı ayar hep aynı kimliği üretir,
çünkü kimlik ayarların hash'inden gelir.

## 3.3 Pareto elemesi (`autotuner/optimizer.py`, `dominates`)

**Sezgi:** Bir telefon hem daha ucuz hem daha hızlı hem de daha hafifse, diğerini listeden
silebilirsiniz. Biri ucuz, öteki hızlıysa ikisi de kalır.

ÖLÇÜM, 1A, 4096 token:

| Ayar | Decode | Prefill | VRAM | Durum |
|---|---|---|---|---|
| A | 86,9 | 2544 | 3744 | Kalır |
| B | 75,7 | 1975 | 4291 | **Elenir**: A her konuda daha iyi |
| C | 17,5 | 1338 | 2930 | Kalır: en az bellek |

**Gürültü ne olacak?** "Açıkça iyi" için iki koşul var: bütün tekrarlar aynı yönü göstermeli ve
fark hızda en az %10, bellekte en az %5 olmalı.

**Neden gecikme ayrı ölçüt değil?** Gecikme iki hızdan hesaplanıyor. Eklesek hız iki kez oy
kullanırdı.

## 3.4 Hedefe göre seçim (`choose`)

**Dengeli puan:** (en iyi gecikme / gecikme)^0,5 × (en az bellek / bellek)^0,5

- A: (3,08/3,08)^0,5 × (2930/3744)^0,5 = 1 × 0,885 = **0,885**
- C: (3,08/10,34)^0,5 × 1 = **0,546**

A kazanır. **Neden çarpım?** Oranları çarpınca birim kaybolur; "saniye" ile "MiB" toplanmaz.
0,5 bir ölçüm değil, tercihtir: gecikmeyi yarılamak, belleği yarılamak kadar değerlidir.

## 3.5 Sınırlı arama (`race`)
**Sezgi:** Yarışta ilk turda çok geride kalanı ikinci tura almazsınız.

İlk turda herkes bir kez ölçülür. Biri her konuda en az onun kadar iyi ve bir konuda iki kat
marjla öndeyse geride kalan elenir. Karmaşıklık: en çok aday × tur. ÖLÇÜM kayıtlarının tekrar
oynatılması: 1A'da 6 yerine 5 ölçüm. Üç adayla bu yalnızca kodun çalıştığını gösterir.

## Benchmark sarmalayıcısından farkı ne?
Sarmalayıcı sayıları gösterir. Bu araç ayrıca: çalıştırmadan önce sığmayanı eler, karşılaştırılamaz
veriyi reddeder, gürültüyü hesaba katar, takası açıklar ve kanıt yoksa **öneri vermez**.
Yine de yöntemlerin hepsi bilinen yöntemler. **Özgün bir araştırma katkımız yok.**

## Hız ve bellek takası

| Karar | Kazanç | Bedel |
|---|---|---|
| Daha az GPU katmanı | Daha az VRAM | ÖLÇÜM: 24/37 katmanda 3,4 kat gecikme |
| Küçük microbatch | ÖLÇÜM: 512 yerine 128, 93 MiB az | Prefill %5–7 yavaş |
| KV sıkıştırma | KV belleği yaklaşık yarıya iner (hesap) | Çıktı kalitesi değişebilir; ölçmedik |

---

# Aşama 4: Gerçek donanımda doğrulama

**1. Ne yaptık?** Aracın önerisini motorun kendi seçimiyle karşılaştırdık.

**2. Neden?** `qwen3:8b` için varsayılan hiç ölçülmemişti. Başlangıç noktası olmadan "daha iyi"
denemez.

**3. Nasıl?** Kuralları ölçümden önce yazdık (D-041), sonra tek oturumda 10 ölçüm yaptık.

**4. Alternatifler?** Kazanç çıkana kadar yeni ayar denemek. Yeterince denerseniz şans eseri iyi
görünen bir sonuç bulursunuz; bu yüzden tek deneme hakkı vardı.

**5. Başka yerde?** A/B testlerinde: önce ölçütü yaz, sonra veriye bak.

## Sonuç (ÖLÇÜM)

| Ayar | Decode | Prefill | VRAM |
|---|---|---|---|
| Motor seçiyor | 57,0 | 2351 | 5193 MiB |
| Microbatch 256 (önerilen) | 57,0 | 2362 | 5106 MiB |
| Microbatch 128 | 57,1 | 2210 | 5075 MiB |

Bellek farkı: (5193 − 5106) / 5193 = **%1,7**. Eşik %5 → **pratik eşdeğerlik**.

## Varsayılan ayar neden autotuner'ı yenebilir?
1. **Varsayılanı yazanlar da ölçüm yapıyor.** Motor boş belleğe bakıp katman sayısını seçiyor.
2. **Model tamamen sığıyorsa seçenek azdır.** Motorun seçtikleri, microbatch 512 adayımızla
   birebir aynı çıktı: 37/37 katman, 8 thread, flash attention açık.
3. **Darboğaz ayar değil.** Decode hızını büyük ölçüde bellek bant genişliği belirler; microbatch
   bunu değiştirmez. (Bu bir yorum; ayrıca ölçmedik.)

Tuner'ın işe yarama ihtimali modelin tam sığmadığı durumlarda daha yüksek. Bunu canlı
denemedik.

## Baseline'ı doğru adlandırmak
"Varsayılan" dediğimiz ayarda bağlamı, tek kullanıcıyı ve kapalı prompt cache'i biz belirledik.
Yani el değmemiş varsayılan değil, **bağlamı sabitlenmiş deneysel baseline**.

## Ölçüm yöntemi
- **Isınma:** ÖLÇÜM: 16 token'lık ısınmada decode yaklaşık 29, asıl ölçümde 57 token/s. Isınma
  olmasaydı ilk sayılar yarı yarıya düşük görünebilirdi.
- **Yeni süreç:** Önceki ayarın izi kalmasın.
- **Ters sıra:** Kart ısınırsa hep aynı ayar zarar görmesin.

## Ölçüm belirsizliği
**Sezgi:** Aynı tartıya üç kez çıkarsanız üç farklı sayı görebilirsiniz.

ÖLÇÜM: aynı etkin ayarın iki ölçümü 2352,7 ve 2349,1 token/s verdi: fark %0,15. Bu, gürültünün
büyüklüğü hakkında fikir verir. Microbatch 128'in %6 yavaş prefill'i gürültüden büyük, ama %10
eşiğimizin altında. **"Gerçek fark" ile "önemli fark" aynı şey değildir.**

En düşük–en yüksek aralığı bir güven aralığı değildir; üç tekrar ve tek gün buna yetmez.

---

# Aşama 5: Paketleme ve yayın hazırlığı

**1. Ne yaptık?** Paketi temiz ortamda kurduk, kayıtları temizledik, yayın belgelerini yazdık.

**2. Neden?** "Benim bilgisayarımda çalışıyor" yetmez.

**3. Nasıl?** Yalnızca yayımlanacak dosyaları ayrı klasöre kopyalayıp testleri orada çalıştırdık.
Paketi internetten bir şey indirmeden kurduk.

**4. Alternatifler?** Asıl kayıtları düzenlemek: kanıtı değiştirmek olurdu. Temiz kopya ürettik ve
56 satırın sayılarının aynı kaldığını kontrol ettik.

**5. Başka yerde?** Log paylaşırken: asıl dosyayı sakla, kopyayı temizle, farkı doğrula.

---

# Problemler, nedenleri ve çözümleri

| Problem | Neden | Çözüm |
|---|---|---|
| Engelli yardımcı ana akışta başlayabilirdi | Harness, dosya varsa çalıştırıyordu | Yalnızca açıkça istenirse çalışıyor |
| "Düşük bellek" daha çok bellek kullananı seçti | Eşitlikte önemsiz hız farkına bakılıyordu | Yalnızca *açık* kazanç yer değiştirtir |
| Ölçülmüş bellek plana yansımadı | Tam yerleşim 37 ve 99 diye iki türlü yazılıyordu | Tek yazım |
| Ölçülmüş değer "tahmin" diye gösterildi | Çıktı metni tek tipti | "Basis" sütunu |
| Oturum 30 dakikayı biraz aşabilirdi | Hash doğrulaması süreye sayılmıyordu | 60 saniye pay ayrıldı |
| Aynı ayar iki kez ölçülecekti | Komut satırları farklı, etkin ayarlar aynıydı | Motorun raporladığı ayarlar karşılaştırılıyor |
| Kayıtlarda program adları vardı | Harness teşhis için topluyordu | Asıl dosya korunur, temiz kopya yayımlanır |
| `autotuner.exe` engellendi | İmzasız başlatıcı, Smart App Control | `python -m autotuner`; ayar değiştirilmedi |

**Çözülmeyenler:** formül başka modelde sınanmadı; native VRAMGuard engelli; GitHub CI hiç
çalışmadı.

---

# Mülakat soruları

**1. Pareto-optimal ne demek?** Bir ölçütü kötüleştirmeden diğerini iyileştiremediğiniz seçenek.
*Yaygın yanlış:* "En iyi tek seçenek." Birden çok olabilir.

**2. Neden tek puan kullanmadın?** Ağırlık keyfidir ve takası gizler. Önce tartışmasız kötüleri
eledim, puanı yalnızca kalanlarda ve açıkça yazarak kullandım.

**3. Elemede döngü oluşabilir mi?** Yalnızca "açıkça iyi" ilişkisine baksaydım evet. Ortalamada
her ölçütte en az eşit olma koşulu döngüyü engeller; en az bir aday hep kalır.

**4. Modeli yüklemeden belleği nasıl bildin?** GGUF başlığındaki tensor boyutları ve KV formülü.
Hesaplama belleği ve sürücü payı ölçüme dayanıyor.

**5. Formülün loglarla birebir uyuşuyor. Doğrulandı mı?** Ağırlık ve KV aritmetik, güvenim
yüksek. Hesaplama belleği aynı veriye uyduruldu; bağımsız modelle sınanmalı.

**6. İki veri kümesini neden birleştirmedin?** Model, sürücü, bağlam ve yöntem farklı. Fark
ayardan mı ortamdan mı, bilinemezdi.

**7. Aracın varsayılandan iyi sonuç bulamadı. Başarısız mı?** Ölçtüğüm durumda kazanç yoktu ve
araç bunu söyledi. Hangi durumda kazanç beklediğimi de açıklayabilirim: modelin tam sığmadığı.

**8. GPU olmadan nasıl test ettin?** Dış bağımlılıkları parametre yaptım, sahte harness kullandım,
sonra 23 kasıtlı hata ekledim; hepsi yakalandı. Donanımı ayrıca tek bir canlı oturumda denedim.

**9. Güvenlik yazılımı programını engelledi, ne yaptın?** Aşmadım. Ana ürünü o parçadan ayırdım.

**10. Eşikleri ne zaman seçtin?** %10 hız eşiğini deneylerden önce. %5 bellek eşiğini geçmiş veriyi
gördükten sonra; bu yüzden geçmiş veride keşif amaçlı, son oturumda önceden sabitti.

**11. İstatistiksel olarak anlamlı mı?** Bunu iddia etmiyorum. Üç tekrar var; pratik eşik
kullandım.

**Önce kendin dene**
- Decode 50, prefill 1000 token/s. 1000 token okuyup 101 token yazmak? *(1 + 100/50 = 3 s.)*
  ILLUSTRATIVE.
- X: 100 token/s, 3000 MiB. Y: 100 token/s, 2900 MiB. Y, X'i eler mi? *(Hayır: fark %3,3, eşik
  %5.)* ILLUSTRATIVE.
- KV cache 144 KiB/token ise 4096 token? *(576 MiB.)*

---

# Önce hangi parçayı çalışmalısın?

| Sıra | Dosya | Kendine sor |
|---|---|---|
| 1 | `autotuner/memory.py` | KV cache'i elle hesaplayabiliyor muyum? |
| 2 | `autotuner/optimizer.py` | B neden elendi, C neden elenmedi? |
| 3 | `tests/test_autotuner.py` | Bir hata eklesem hangi test düşer? |
| 4 | `autotuner/benchmark.py` | Canlı koşu hangi koşullarda başlamaz? |
| 5 | `experiments/phase_1/harness.py` | Watchdog süreci nasıl durduruyor? |

Alıştırma: `dominates` içindeki "ortalamada en az eşit" koşulunu sil, testleri çalıştır ve hangi
testin neden düştüğünü açıkla.

**Sırada ne öğrenmeli?** Pareto ve çok amaçlı seçim, ölçüm istatistiği, attention ve KV cache,
işletim sistemi bellek yönetimi, paketleme ve CI.
