# Phase 1B Recovery Raporu

Tarih: 2026-12-30. Çalıştırma: `20261230-102753`

## 1. Genel durum
**Deney tamamlandı; asıl bellek sınırı sorusu UNVERIFIED.** İzin verilen tek denemede 27/27
ölçüm geçerli, süre 6 dk 12 sn. Mod yeniden DEVELOPMENT MODE.

## 2. Sonuç
- **Aday tersinme yok, cliff yok.** 512 token'da seçim yapmanın kaybı %0.
- Üç microbatch boyutu pratikte eşit; hiçbir fark %10 eşiğine ulaşmıyor.

| 2048 token derinlikte | U128 | U256 | U512 |
|---|---|---|---|
| Decode (token/s) | 55,57 | 55,40 | 55,14 |
| Prefill (token/s) | 2138 | 2272 | 2295 |
| İstek süresi (s) | 3,24 | 3,19 | 3,20 |
| Process VRAM, en yüksek (GiB) | 4,96 | 5,02 | 5,06 |

![Grafikler](../../experiments/phase_1b_recovery/plots/20261230-102753.svg)

## 3. Hipotez açısından
- **Aleyhte:** tersinme ve cliff bu koşullarda da görülmedi.
- **Lehte, ama önemsiz:** U128 ile U512 istek süresinde yer değiştiriyor; fark en çok %1,5.
- **Yanıtlanmadı:** kart en çok 5,77 / 7,95 GiB doldu. Bellek baskısı hâlâ test edilmedi.

## 4. Bellek ve kabul kuralı
- Tahmin 5,035 GiB, ölçülen tepe 5,062 GiB (+%0,5). KV cache tam 324 MiB.
- Deney başındaki öngörü 6,066 GiB idi, kabul edildi.
- Dış kullanım yalnızca 0,025 GiB oynadı. Kural zorlanmadığı için **doğrulanmış sayılmaz**.

## 5. Donanım yükü
GPU en çok 60 °C, hotspot 76 °C, 157 W. En düşük boş RAM 5,77 GiB. Çökme yok; tüm
sunucular kapandı.

## 6. Sınırlamalar
- AMD sürücüsü değişti (32.0.31044.16 → 32.0.32031.5009). 1A hızlarıyla karşılaştırılamaz.
- Harness sürücü sürümünü kaydetmiyor; paylaşılabilir manifest'e sonradan eklendi. Yeni bir
  deneyden önce düzeltilmeli.
- Tek model, tek makine, en çok 2048 token, istek başına 1–3 bellek örneği.
- Çıktı kalitesi ölçülmedi.

## 7. Yön kararı (proje sahibi)

| Seçenek | Değerlendirme |
|---|---|
| A) Özgün hipotez | İki tamamlanan deney de desteklemedi |
| **B) Risk-aware bellek tahmini** | **Önerilen.** Önce yalnızca literatür taraması; kanıtımız henüz zayıf |
| C) AMD/Vulkan regresyon tespiti | Sürücü değişimi 1A tekrarıyla karşılaştırma fırsatı veriyor; yeni onay gerekir |
| D) Bitirmek veya yeniden tasarlamak | Savunulabilir |

Ayrıntı: [sonuçlar](../experiments/PHASE_1B_RECOVERY_RESULTS.md) ·
[bulgular](../research/PHASE_1B_RECOVERY_FINDINGS.md) ·
[öğrenme](../learning/PHASE_1B_RECOVERY_LEARNING_TR.md)

## 8. Git
Commit yok, remote yok. Önerilen mesaj:
`feat: add phase 0-1b research, measurement harness and results`
