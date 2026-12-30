# Oturum Devir Notu

Tarih: 2026-12-30. Mod: DEVELOPMENT MODE.

## Mevcut durum

| Aşama | Durum |
|---|---|
| Phase 0 | Tamamlandı |
| Phase 1A (`qwen3:4b`) | Tamamlandı: 18/18 geçerli, tersinme ve cliff yok. Bu koşullarda NO-GO |
| Phase 1B (`qwen3:8b`) | 6,5 GiB güvenlik sınırında durdu, 0/36 ölçüm. INCONCLUSIVE |
| Phase 1B Recovery | Tamamlandı: 27/27 geçerli, tersinme ve cliff yok. Bellek sınırı sorusu açık |
| Phase 2A (araştırma ve tasarım) | Tamamlandı. PIVOT onaylandı |
| Phase 2B-1 (yazılım, çevrimdışı) | Tamamlandı. Donanımda doğrulanmadı |
| Phase 2B-2 (donanım testi) | BLOCKED, ertelendi: Smart App Control. Ölçüm yok |
| **AutoTuner MVP** | Çevrimdışı ve tek canlı oturumla doğrulandı: 10/10 geçerli, pratik eşdeğerlik |

## Bekleyenler (proje sahibi)
1. GitHub deposu oluşturma, push ve sürüm için ayrı onay. Komutlar:
   [yayın hazırlığı](docs/RELEASE_READINESS.md). İlk yerel commit için `git log`; remote yok.
2. Push sonrasında ilk CI sonucuna bakmak.

Lisans: MIT, Copyright (c) 2026 Bahattin Böber.

## Bilinmesi gerekenler
- Ana ürün `autotuner/`; `python -m autotuner --help` ile başlayın. Varsayılan hiçbir komut
  model yüklemez.
- `optimize --live` bir kez gerçek donanımda çalıştı ([sonuç](docs/FINAL_BENCHMARK_RESULTS.md)).
  O onay kullanıldı; yeni canlı oturum yeni onay ister.
- Recovery verisinin yayın kopyası `public/` klasöründe. Program adlarını içeren asılları
  `.gitignore` dışarıda tutar; silmeyin.
- Smart App Control, `pip` kurulumunun ürettiği imzasız `autotuner.exe`yi engelleyebilir.
  Windows'ta `python -m autotuner` kullanın.
- Native VRAMGuard araçları (`experiments/phase_2b/`) UNVERIFIED. Smart App Control kapatılmaz
  ve aşılmaz; native testler BLOCKED olarak atlanır.
- Özgün sıralama tersinmesi hipotezi kapatıldı (çürütülmedi); onun için yeni deney yok.
- AMD sürücüsü 2026-12-30'da değişti: 32.0.31044.16 → 32.0.32031.5009. 1A hızları yeni
  sürücüyle karşılaştırılmaz.
- Motorun bildirdiği boş VRAM, dış kullanım 697'den ~1150 MiB'a çıkarken 7275 MiB'da sabit
  kaldı. Daha yüksek kullanımda davranışı bilinmiyor.

## Devam etme
Claude Code'u proje klasöründe açın ve şunu yazın: `SESSION_HANDOFF.md dosyasını oku ve
kaldığımız yerden devam et`. Ayrıntı: [MVP raporu](docs/FINAL_PROJECT_REPORT_TR.md).

## Veriler
- Ham kayıtlar: `experiments/*/raw/`. Git'e girmez, **yalnızca bu bilgisayarda** durur.
- Paylaşılabilir kopyalar: `experiments/*/manifests/`, `processed/`, `plots/`, `public/` ve
  `experiments/mvp_validation/`.
