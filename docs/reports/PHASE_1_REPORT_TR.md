# Phase 1 Sonuç Raporu

Tarih: 2026-12-29. Çalıştırma: `20261229-111837`

## 1. Genel durum
**Complete.** Onaylanan pilot bitti; mod yeniden DEVELOPMENT MODE.

## 2. Phase 0 denetimi
Belgeler ve öğrenme protokolü tamdı. Ölçümden önce araç, profil sayısı ve eşik
(%5 → %10) güncellendi ve kaydedildi.

## 3. Ortam
RX 9060 XT (7,95 GiB), sürücü 32.0.31044.16, native Windows Vulkan. Ollama 0.40.26
içindeki `llama-server` (commit `868803eb5`). Model: `qwen3:4b`, Q4_K_M. Sunucu, Vulkan
kütüphanesi ve model hash'leri doğrulandı.

## 4. Hipotez
Kısa bağlamda kazanan ayar uzun bağlamda kaybediyor mu? İki blokta da aynı sıralamanın
korunması hipotezi desteklemez. Öyle oldu.

## 5. Metodoloji
3 profil × 3 derinlik × 2 blok, ters sıra, sabit 8448 kapasite, 128 üretilen token.
Ölçümden önce iki güvenlik açığı kapatıldı: süre ve telemetri sınırı artık istek
sırasında da denetleniyor; GPU değeri olmayan telemetri canlı sayılmıyor.

## 6. Sonuçlar (iki ölçümün ortalaması)

| Derinlik | Metrik | A: varsayılan | B: FA kapalı | C: 24/37 katman |
|---|---|---|---|---|
| 512 | Decode (token/s) | **102,0** | 95,2 | 28,5 |
| 4096 | Decode | **86,9** | 75,7 | 17,5 |
| 8192 | Decode | **74,8** | 50,9 ⚠ | 12,1 |
| 512 | Prefill (token/s) | **2593** ⚠ | 2365 ⚠ | 1199 ⚠ |
| 4096 | Prefill | **2544** ⚠ | 1975 | 1338 |
| 8192 | Prefill | **2238** | 1458 ⚠ | 1167 |
| 8192 | Motor süresi (s) | **5,4** | 8,1 ⚠ | 17,6 |
| – | GPU belleği, process (GiB) | 3,66 | 4,19 | 2,96 |

⚠: bloklar arası fark %10'u aştı, güvenilmez. TTFT, sıcaklık ve saat hızı: ölçülmedi.

## 7. Bulgular
- Sıralama her derinlikte ve metrikte A > B > C. **Tersinme yok, cliff yok.**
- A'nın B'ye decode üstünlüğü %7'den %36–59'a büyüdü.

![Grafikler](../../experiments/phase_1/plots/20261229-111837.svg)

## 8. Teknik yorum
Flash attention, A–B farkı için güçlü aday açıklama; ama komutlarda `--fit` de farklıydı,
yani izole edilmedi. C'nin yavaşlığı CPU'ya taşınan katmanlarla uyumlu. Ayrıntı:
[PHASE_1_FINDINGS.md](../research/PHASE_1_FINDINGS.md)

## 9. Hatalar
- **Çözüldü:** GPU'nun listelenmemesi, test döngüsü, watchdog açığı.
- **Çözülmedi:** 512 token prefill'in bloklar arasında %33–59 değişmesi; B'nin 8192'deki
  oynaklığı.

## 10–11. Öğrenme ve mülakat
[PHASE_1_LEARNING_TR.md](../learning/PHASE_1_LEARNING_TR.md) ·
[PHASE_1_INTERVIEW_TR.md](../learning/PHASE_1_INTERVIEW_TR.md)

## 12. Araştırma kararı
**NO-GO FOR CURRENT HYPOTHESIS**, yalnızca test edilen koşullar için. Varsayılan ayar her
yerde kazandı; tuner'ın iyileştireceği bir şey bulunmadı.

## 13. Sınırlamalar
Bellek baskısı test edilmedi (en çok 5,14 / 7,95 GiB). Tek model, tek makine, iki tekrar,
yalnızca bir yakın profil çifti. Kalite ölçülmedi.

## 14. Donanım yükü
4 dk 18 sn. Toplam VRAM en çok 5,14 GiB, boş RAM en az 5,79 GiB. Kararlılık sorunu yok.

## 15. Dosyalar
`experiments/phase_1/`: harness, analiz, grafik kodu, testler, yapılandırma, ham veri
(yalnızca yerel), manifest, işlenmiş veri, grafik. `docs/`: metodoloji, sonuçlar,
bulgular, öğrenme, mülakat, bu rapor.

## 16. Git
Commit yok, remote yok. Önerilen mesajlar:
1. `docs: establish project foundation and research plan`
2. `feat: add minimal phase 1 pilot harness`
3. `docs: report phase 1 pilot results`

## 17. Sonraki adım
Phase 0'da yazılan kural: tersinme yoksa bellek sınırına yakın **tek** bir modelle bir kez
daha test et, yine yoksa yön değiştir. Aday: yerel `qwen3:8b`. Phase 2 başlatılmadı.
