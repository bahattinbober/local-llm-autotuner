# Phase 0 Sonuç Raporu

Tarih: 2026-12-29

## 1. Genel durum

- **Durum:** Tamamlandı. Sınırlamalar 8. ve 11. bölümde.
- **Mod:** DEVELOPMENT MODE. Model yüklenmedi, GPU inference çalıştırılmadı.
- **Yapılan iş:** inceleme, araştırma, hipotez, deney tasarımı, belgeler.

## 2. Donanım ve yazılım

| Bileşen | Beklenen | Bulunan |
|---|---|---|
| CPU | Ryzen 7 5700X | Aynı, 8 çekirdek / 16 thread |
| GPU | RX 9060 XT 8 GB | Aynı; 7,95 GiB, boşta 0,94 GiB dolu |
| Mimari | gfx1200 | Doğrudan okunmadı, dolaylı kaynaktan |
| RAM | 16 GB DDR4 | Aynı, 2 × 8 GiB, 3200 MT/s |
| Disk | 512 GB | **1 TB NVMe** |
| İşletim sistemi | Windows 11 + WSL2 | Aynı, Ubuntu 24.04.5 |
| Vulkan | – | Native Windows'ta çalışır durumda (1.4) |
| WSL ROCm | – | `/dev/kfd` yok |
| Model | Qwen3 4B | Var; ayrıca `qwen3:8b`, `qwen3.5:4b` |
| Bağımsız llama.cpp | – | Bulunamadı |

Ayrıntı: [ENVIRONMENT_INVENTORY.md](../architecture/ENVIRONMENT_INVENTORY.md)

## 3. Araştırma

Verilen 13 repo ve 11 issue'nun tamamı mevcut. "WA-Tuner" bulunamadı: UNVERIFIED.
Makalelerin çoğu özet düzeyinde okundu. Kaynaklar:
[PRIOR_ART.md](../research/PRIOR_ART.md)

## 4. Rakip analizi

- **En yakın rakip:** `troehrig/llama-cpp-autotune`. Aşamalı eleme, bağlam ağırlıklı
  puanlama ve uzun bağlam doğrulaması zaten var.
- **En güçlü akademik örtüşme:** LLMSYS-HPOBench (ucuz testlerin yanıltabilmesi) ve
  Norn (bağlama göre değişen yerleşim).
- **Açık görünen dar alan:** 8 GB AMD/Vulkan'da sıralama kararlılığının ölçülmesi ve
  kısa testin ne zaman güvenilir olduğunun ucuza anlaşılması. Özgünlük kanıtlanmadı.

## 5. Hipotez

Bellek formülünün tahmin ettiği tersinmeleri (Type F), gerçek hız tersinmelerinden
(Type P) ayırıyoruz. H0: önceden seçilen çiftlerde anlamlı Type P tersinmesi yok.
[RESEARCH_HYPOTHESIS.md](../research/RESEARCH_HYPOTHESIS.md)

## 6. İlk deney

`qwen3:4b`, 6 ayar, 4 derinlik, 2 blok, native Vulkan. **Çalıştırılmadı.**
[PHASE_1_EXPERIMENT_PLAN.md](../experiments/PHASE_1_EXPERIMENT_PLAN.md)

## 7. Dosyalar

`README.md`, `AGENTS.md`, `CLAUDE.md`, `.gitignore` ve `docs/` altında 9 belge. Yerel
Git deposu oluşturuldu; commit ve remote yok.

## 8. Sorunlar

| Sorun | Neden | Sonuç |
|---|---|---|
| WSL kontrolü boş döndü | Dış kabuk değişkeni önce işledi | Düzeltildi |
| VRAM ~4 GiB göründü | 32 bit alan | 64 bit değer kullanıldı |
| `llama-bench` kapasiteyi derinlikle büyütüyor | Aracın tasarımı | Aşama D planlandı, **açık** |
| GPU sıcaklığı okunamıyor | Güvenilir araç belirlenmedi | **Açık** |

## 9–10. Öğrenme ve mülakat

[PHASE_0_LEARNING_TR.md](../learning/PHASE_0_LEARNING_TR.md)

## 11. Riskler

- Tersinme bu donanımda olmayabilir.
- 4B model VRAM baskısını test edemez; olumsuz sonuç sınırlı anlam taşır.
- Özgünlük alanı dar.
- Tek makine, tek sürücü.
- Steam'in Vulkan katmanları sonucu veya kararlılığı etkileyebilir.

## 12. Phase 1 gereksinimleri

1. Aşama A ve B için BENCHMARK MODE izni.
2. Yaklaşık 31 MB'lık resmî llama.cpp Vulkan paketi.
3. Ollama model dosyasını salt okunur açma izni. Model indirilmeyecek.
4. Araçların WSL yerine native Windows Python'da çalışması için onay (D-003).

## 13. Yük ve süre

Yaklaşık 25–30 dakika; GPU yoğun, bazı ayarlarda CPU da yoğun. Süre, varsayılan
hızlara dayanıyor ve smoke test'te düzeltilecek. Üst sınır 30 dakika. VRAM hesabı
~3,5 GiB + buffer. Oyun ve ağır uygulamalar kapatılmalı.

## 14. Kabul kriterleri

| # | Kriter | Durum |
|---|---|---|
| 1 | İzole çalışma alanı | Karşılandı |
| 2 | Ortam belgeleri | Karşılandı |
| 3 | Doğrulanmamış bilgiler etiketli | Karşılandı |
| 4 | Önceki çalışmalar | Karşılandı; WA-Tuner UNVERIFIED |
| 5 | En yakın rakipler | Karşılandı |
| 6 | Mevcut özellikler ile önerilen katkı ayrımı | Karşılandı |
| 7 | Yanlışlanabilir hipotez | Karşılandı |
| 8 | Güvenli deney tasarımı | Karşılandı; komutlar hedef build'de denenmedi |
| 9–10 | Kurallar ve öğrenme protokolü | Karşılandı |
| 11 | Türkçe eğitim raporu | Karşılandı |
| 12 | Yetkisiz ağır işlem yok | Karşılandı |

**Sonraki adım:** Phase 1 için açık onay bekleniyor.
