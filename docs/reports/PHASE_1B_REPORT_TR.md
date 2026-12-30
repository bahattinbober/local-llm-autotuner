# Phase 1B Sonuç Raporu

Tarih: 2026-12-29. Çalıştırma: `20261229-115022`

## 1. Genel durum
**Blocked: güvenlik sınırında durdu.** 36 ölçümün hiçbiri yapılmadı. Mod yeniden
DEVELOPMENT MODE. Yalnızca onaylanan Seçenek 1 (6,5 GiB sınırı) çalıştırıldı.

## 2. Ne oldu?
1. Hash kontrolleri geçti; sistem başlangıç koşullarını sağladı.
2. `qwen3:8b` 7,8 saniyede, 37/37 katmanla GPU'ya yüklendi.
3. İlk küçük istek işlenirken kartın toplam VRAM kullanımı 6,51 GiB oldu.
4. Harness 6,5 GiB sınırı nedeniyle kendi sunucusunu kapattı. Tekrar denenmedi.

## 3. Neden durdu?

| | Başlangıç (en düşük) | Durma anı |
|---|---|---|
| Bizim process | 0,04 GiB | 5,29 GiB |
| Diğer her şey | 0,98 GiB | **1,22 GiB** |
| Toplam | 1,01 GiB | **6,51 GiB** |

- Bizim process tahminin %1,3 altında kaldı.
- Diğer kullanım 0,24 GiB arttı. Artmasaydı toplam ~6,27 GiB olurdu.
- Chrome açıktı ve güçlü bir aday, ama program bazında kayıt olmadığı için kanıtlanmadı.
- **Plan hatası:** Başlangıç eşiği en kötü durumda yalnızca 0,04 GiB pay bırakıyordu.
  Masaüstündeki oynama önceden biliniyordu; hesaba katılmalıydı.

## 4. Performans sonuçları
Prefill, decode, sıralama, tersinme, cliff ve regret: **ölçülemedi**.

## 5. Bellek tahmini

| MiB | Tahmin | Gerçek |
|---|---|---|
| GPU ağırlıkları | 4644 | 4643,78 |
| KV cache | 612 | 612,00 |
| Compute buffer | ~133 | 92,26 |
| Process toplamı | ~5485 | ~5416 |

## 6. Araştırma kararı
**INCONCLUSIVE.** Hipotez için lehte veya aleyhte yeni kanıt yok. Phase 1A sonucu aynen
geçerli.

## 7. Phase 1A ile karşılaştırma
Hız karşılaştırılamaz. Bellekte KV hesabı iki modelde de tam tuttu. 1A'da incelenen dört
process'te diğer kullanım 0,91–0,99 GiB arasında kalmıştı; bu kez 1,22 GiB'a çıktı.

## 8. Donanım yükü
Oturum 20 saniye. En düşük boş RAM 4,21 GiB, shared GPU belleği 0,04 GiB, GPU 41 °C.
Çökme veya kararsızlık yok.

## 9. Sınırlamalar
Tek process ve tek ayar. Derin prompt'larda bellek kullanımı görülmedi. Modelin doğru
çıktı ürettiği doğrulanmadı, çünkü hiçbir istek tamamlanmadı.

## 10. Seçenekler
1. **Önerilen:** Chrome ve diğer GPU programları kapalıyken Seçenek 2 (7,2 GiB sınırı).
   Başlangıç eşiği en çok 1,0 GiB olmalı. Yeni onay gerekir.
2. Aynı koşullarda Seçenek 1'i tekrarlamak. Bellek sorusu için zayıf bir test.
3. Yön değiştirmek: bellek tahmini, AMD/Vulkan regresyon tespiti veya ölçüm protokolü.
   Değerlendirme: [PHASE_1B_FINDINGS.md](../research/PHASE_1B_FINDINGS.md)

## 11. Öğrenme
[PHASE_1B_LEARNING_TR.md](../learning/PHASE_1B_LEARNING_TR.md): 12 soru, hesaplar ve
mülakat soruları.

## 12. Git
Commit yok, remote yok. Önerilen mesajlar:
1. `feat: extend phase 1 harness for the memory-constrained study`
2. `docs: report phase 1b stopped at the memory safety limit`
