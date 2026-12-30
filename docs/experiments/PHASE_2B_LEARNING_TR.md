# Phase 2B-1 Öğrenme Raporu

**ÖLÇÜM:** gerçek kayıt. **SENTETİK / ILLUSTRATIVE:** uydurma öğretici sayı.
Yollar, başka klasör yazmıyorsa `experiments/phase_2b/` altındadır.

## 1. Ne geliştirdik?
Bir termometre ile kontrollü bir ısıtıcıya benzer bir düzenek:

- **Probe (`vg_probe`):** termometre. Windows ve Vulkan'ın bellek sayılarını okur.
- **Holder (`vg_hold`):** ısıtıcı. İstenen kadar VRAM tutar, sonra bırakır.
- **Orkestrasyon (`experiment.py`):** ısıtıcıyı adım adım açar, her adımda ölçer.
- **Analiz (`responsiveness.py`):** termometre değişime ne kadar tepki verdi?

Bu aşamada düzeneği kurduk, fişe takmadık.

## 2. Neden geliştirdik?
ÖLÇÜM: diğer programların VRAM kullanımı 697'den yaklaşık 1150 MiB'a çıkarken motorun
bildirdiği boş bellek 7275 MiB'da kaldı. Bu bir hata olmayabilir. Daha yüksek kullanımda ne
olduğunu öğrenmek için dış kullanımı **bizim** kontrol etmemiz gerekiyor.

## 3. Nasıl geliştirdik?
1. Araçlara baktık: C++ derleyicisi vardı, Vulkan SDK yoktu.
2. Karar mantığını GPU çağrılarından ayırdık. Böylece aynı kod sahte GPU ile çalışıyor.
3. Güvenliği katmanlara böldük. Biri bozulsa diğeri durduruyor.
4. Testleri yazdık, sonra kodu bilerek bozup testlerin yakaladığını denetledik.

### Modüller nasıl konuşuyor?

```
vramguard.py → experiment.py → live.py → vg_hold.exe   ("grow 268435456 1200000000")
                                       → vg_probe.exe  ("read" → bir satır JSON)
                                       → Monitor       (sayaçları okur, sınırda durdurur)
             → responsiveness.py → report.md
```

Süreçler arası dil bilerek basit: bir satır komut, bir satır JSON yanıt.

### Önemli fonksiyonlar

| Yer | Görev | Girdi → çıktı | Nasıl başarısız olur? |
|---|---|---|---|
| `experiments/phase_1/fingerprint.py`, `collect` | Ortam kaydı | GPU seçimi → alanlar | Alan "unavailable" ve nedeniyle yazılır |
| `telemetry.py`, `reading` | Tek sayıyı doğrular | Ham değer → `Reading` | Değer `None`, `problem` dolu |
| `telemetry.py`, `read_probe` | Probe yanıtını çevirir | JSON → okumalar | Yanlış GPU ise değer kullanılmaz |
| `experiment.py`, `Experiment.reach` | Hedefe küçük adımlarla gider | Hedef → ulaşıldı mı | Tavanı aşacaksa `False`; ölçüm yoksa `StopRun` |
| `responsiveness.py`, `ratio` | Tepki oranı | Düşüş, artış, gürültü → oran | Artış küçükse oran yok |
| `native/probe_core.h`, `Probe::open` | GPU'yu seçer | Kimlik → hata metni | Eşleşme yoksa başka GPU'ya geçmez |
| `native/hold_core.h`, `Holder::grow` | Bellek ayırma kararı | Miktar, kullanım → JSON | Her şeyi bırakır, oturumu bitirir |

**Örnek 1: "yok" ile "sıfır" farklıdır**
```python
reading("adapter_dedicated_usage_bytes", 0, t)     # value=0,    problem=None
reading("adapter_dedicated_usage_bytes", None, t)  # value=None, problem="counter not reported"
```
Yok olan ölçümü 0 saysaydık "kart boş" sanıp bellek ayırabilirdik.

**Örnek 2: donmuş sayaca karşı koruma**
```cpp
if (std::max(used, *baseline + held) + bytes > limits.total) return stop("...");
```
Sayaç güncellenmese bile kendi tuttuğumuz miktarı biliyoruz. İkisinden büyüğünü kullanıyoruz.

## 4. Alternatifler ve neden seçmedik?

| Alternatif | Neden değil? |
|---|---|
| Vulkan SDK kurmak | Kurulum onayı gerekir; küçük bir başlık yetti |
| Her şeyi Python `ctypes` ile yapmak | Yapı hataları derleme anında yakalanmaz |
| Holder'ı Vulkan ile yazmak | Daha çok elle tanım gerekirdi; D3D12 başlıkları hazır |
| Dış yük olarak oyun veya ikinci model | Miktar kontrol edilemez |
| Hazır eşikleri sessizce düzeltmek | Kuralı sonradan değiştirmek güveni bozar; iki sonucu da yazıyoruz |

## 5. Başka projelerde nasıl kullanırız?
- **Kapsam etiketi:** Kubernetes'te pod belleği ile node belleği de aynı şey değildir.
- **Fail-closed:** Ölçüm yoksa dur. Ödeme ve robotik sistemlerinde de geçerli.
- **Bağımlılığı dışarıdan verme:** `experiment.py` makineyi parametre alır; simülasyon ve
  gerçek donanım aynı kodu kullanır.
- **Heartbeat:** Karşı taraf sustuysa kaynağı bırak.

## 6–8. Problemler, nedenleri ve çözümleri

| Problem | Neden | Çözüm |
|---|---|---|
| Geçerli ölçümler atılıyordu | Python'da `0.0` "yanlış" sayılır; `filter(None, …)` onu sildi | Açıkça `is not None` denetimi ve test |
| Az örneklenen seri "eksik veri" uyarısı verdi | "Ölçülmedi" ile "ölçülemedi" karışmıştı | İki durum ayrıldı |
| Derleme durdu | Yapıda elle hizalama uyarısı | Doğal hizalı tür kullanıldı, uyarı susturulmadı |
| Bir kasıtlı hata yakalanmadı | Aynı GPU için iki sayaç satırı denenmemişti | Yeni test |
| Eşik kuralı eksikti | Plan, uyuşmayan tekrarları düşünmemişti | Eski kural korundu, yanına öneri kondu |

## 9. Neyi henüz çözemedik?
- Kod gerçek sürücüyle hiç konuşmadı.
- Tutulan belleğin sayaçta görünüp görünmeyeceğini bilmiyoruz.
- Bütçenin yüksek dış kullanımdaki davranışı hâlâ açık.

## 10. Yanlış sayacı kullanırsak ne olur?
ÖLÇÜM: process değerlerinin toplamı 3,12 GiB, adaptör değeri 1,05 GiB idi. Paylaşılan
bellek her programa ayrı yazıldığı için toplam şişer. Toplamı kullansaydık yaklaşık 2 GiB'ı
boşuna dolu sanırdık. Tersi daha tehlikeli: Vulkan'ın kendi kullanımımızı gösteren değerini
"kartın kullanımı" sanırsak kartı boş zannederiz.

## 11. Fiziksel boş VRAM neden Vulkan budget değildir?
**Benzetme:** Budget, bankanın size tanıdığı harcama limitidir. Boş VRAM ise kasada o an
kalan paradır. Kasadaki para azalınca limitiniz hemen değişmeyebilir.

ÖLÇÜM (Chrome açık): kapasite 8144 MiB, kullanım yaklaşık 1150 MiB.
- Tahmini boş: 8144 − 1150 = **6994 MiB**
- Budget: **7275 MiB**

Fark 281 MiB. İkisi de doğru olabilir, çünkü **farklı sorulara** yanıt veriyorlar.

## 12. WDDM nedir?
Windows Display Driver Model: Windows'un GPU'yu programlar arasında paylaştırma düzeni.

1. Program bellek ister. Bu istek (**allocation**) VRAM'de yer aldığını kanıtlamaz.
2. Windows belleği VRAM'e yerleştirir. Buna **residency** (yerleşik olma) denir.
3. VRAM dolarsa bir kısmı sistem RAM'ine taşınabilir (**eviction**). Program çalışır ama
   yavaşlayabilir.
4. Her programa bir **budget** önerilir. Microsoft'a göre bu esas olarak bellek baskısı
   altında uygulanır.

Bu yüzden holder'ın "256 MiB ayırdım" demesini yeterli saymıyoruz; adaptör sayacının da
artmasını bekliyoruz.

## 13. C++ ile Python arasında neden köprü kurduk?
Vulkan, DXGI ve D3D12 C/C++ arayüzleridir. Deney akışı ve analiz ise Python'da daha kısa ve
kolay test edilir. Köprü olarak **ayrı süreç ve JSON** seçtik:

- Holder zaten ayrı bir süreç olmalı; ölçmek istediğimiz şey "başka programın" etkisi.
- Sürücü çökerse Python ayakta kalır ve kaydı yazar.
- Süreç bitince Windows GPU belleğini geri alır.

Bedeli: süreç başlatma gecikmesi ve metin çevirme. Bizim hızımız için önemsiz.

## 14. Mock, fixture ve donanım testi

| Tür | Bizdeki örnek | Neyi gösterir? |
|---|---|---|
| **Mock** (sahte parça) | `native/selftest.cpp` içindeki sahte sürücü | Kodumuz sürücünün yanıtına doğru davranıyor mu? |
| **Fixture** (hazır veri) | `fixtures/threshold.json` | Bilinen girdiye beklenen sonuç çıkıyor mu? |
| **Donanım testi** | Phase 2B-2 | Gerçek sürücü beklediğimiz gibi mi? |

## 15. Testler geçti, neden kanıt değil?
Sahte sürücüyü **biz** yazdık. Vulkan'ı yanlış anladıysak sahte sürücü de aynı yanlışı
taşır ve test yine geçer. Uçuş simülatörü pilotu eğitir, ama uçağın motorunu sınamaz.

## Tepki oranı

**Sezgi:** Odadaki sıcaklık 10 derece arttı, termometre 5 gösterdi. Tepki 0,5.

`tepki = bildirilen değerdeki düşüş / dış kullanımdaki artış`

ILLUSTRATIVE: dış kullanım 1000'den 5000 MiB'a çıktı (artış 4000).
- Budget 7275 → 7275: 0 / 4000 = **0**
- Budget 7275 → 3275: 4000 / 4000 = **1**
- Budget 7275 → 5275: 2000 / 4000 = **0,5**

**Neden korelasyon değil?** Budget her adımda yalnızca %1 düşseydi korelasyon −1, yani
"kusursuz ilişki" olurdu. Tepki ise 0,01, yani pratikte yok.

**Tek sayı ne zaman yanıltır?** SENTETİK `threshold` senaryosunda 2 GiB'a kadar tepki 0,
sonrasında tam. 4 GiB'taki oran 0,5 çıkar ama "yarım tepki" demek yanlıştır. Bu nedenle
adım adım oranlara da bakıp "nonlinear" uyarısı veriyoruz.

## 16. Mülakat soruları

**1. Allocation ile residency farkı nedir?** İlki ayrılan bellektir, ikincisi o an VRAM'de
olmasıdır. *Yaygın yanlış:* "Ayırma başarılıysa VRAM'dedir."

**2. Process değerlerini neden toplamıyorsun?** Paylaşılan bellek birden çok kez sayılır.
Adaptör sayacını kullanırım.

**3. Fail-open ve fail-closed farkı?** Ölçüm kaybolunca ilki devam eder, ikincisi durur.
Kaynak tüketen bir araçta ikincisini seçerim.

**4. Watchdog neden ayrı olmalı?** Ana kod bir sürücü çağrısında takılabilir; takılan kod
kendini durduramaz.

**5. SDK yokken Vulkan'ı nasıl çağırdın, riski ne?** Yapıları resmî kayda göre tanımladım,
boyutları derleme anında denetledim. Risk: boyut doğru, alanın anlamı yanlış olabilir.
Donanım testi bu yüzden tek okumayla başlıyor.

**6. Testlerin iyi olduğunu nasıl anlarsın?** Kodu bilerek bozarım (**mutation testing**).
Test geçmeye devam ediyorsa eksiktir. Bizde 12 hatadan 1'i kaçtı.

**7. Önceden yazılmış eşik eksik çıktı, ne yaparsın?** Sessizce değiştirmem. Eskisini
uygular, düzeltmeyi veri gelmeden önce yanında önerir ve onay isterim.

**8. Yeni açılan süreçle uzun süredir çalışanı neden ayrı ölçüyorsun?** Windows farklı
bütçe verebilir. Karıştırırsam zaman etkisi ile süreç etkisini ayıramam.

**Önce kendin dene** (ILLUSTRATIVE)
- Artış 3000, düşüş 2700 MiB. Tepki? *(0,9: responsive.)*
- Artış 100, düşüş 100 MiB. Sonuç 1 mi? *(Hayır; artış 256 MiB'ın altında, oran verilmez.)*
- Kullanım 5,9 GiB, adım 256 MiB, tavan 6 GiB. İzin var mı? *(Hayır: 6,15 GiB.)*
