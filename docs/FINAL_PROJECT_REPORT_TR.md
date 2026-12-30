# Son Proje Raporu

Tarih: 2026-12-30

## 1. Durum

| Alan | Durum |
|---|---|
| Çevrimdışı MVP | Tamamlandı |
| Donanım doğrulaması | Onaylanan kapsamda tamamlandı: tek model, tek iş yükü, tek oturum |
| Paket | Linux'ta tamam. Windows'ta `python -m autotuner` çalışıyor; `autotuner.exe` engellenebilir |
| GitHub CI | [İlk çalışmada geçti](https://github.com/bahattinbober/local-llm-autotuner/actions/runs/52720594555): 4/4 iş; 8 native test atlandı |
| Yayın | [GitHub deposu](https://github.com/bahattinbober/local-llm-autotuner) herkese açık, sürüm v0.1.0 |

## 2. Son ölçümün sonucu: pratik eşdeğerlik
`qwen3:8b`, bağlam 2304, prompt 1024, yanıt 128 token:

| Ayar | Decode | Prefill | Uçtan uca | VRAM |
|---|---|---|---|---|
| Motor kendi seçiyor | 57,0 | 2351 | 2672 ms | 5193 MiB |
| Microbatch 256 (önerilen) | 57,0 | 2362 | 2668 ms | 5106 MiB |
| Microbatch 128 | 57,1 | 2210 | 2693 ms | 5075 MiB |

- **Önerilen ayar varsayılandan hızlı değil.** %1,7 daha az bellek kullanıyor; eşiğimiz %5.
- Motor, microbatch 512 ayarının aynısını kendisi seçti. Araç bunu fark edip tekrar ölçmedi.
- 10/10 ölçüm geçerli. En yüksek VRAM 5,83 GiB, en düşük boş RAM 5,96 GiB, süre 8 dakika 10
  saniye. Güvenlik olayı yok.
- Ayrıntı: [FINAL_BENCHMARK_RESULTS.md](FINAL_BENCHMARK_RESULTS.md).

## 3. Araç ne işe yarıyor?
- Modeli yüklemeden neyin belleğe sığacağını tahmin eder ve sığmayanı nedeniyle reddeder.
- Ölçümleri karşılaştırır, hız, düşük bellek veya dengeli hedefe göre öneri verir.
- Kazanç yoksa bunu söyler; kanıt yetersizse öneri vermez.

Asıl değer daha çok "neyi denememek gerektiği": 1A verisinde 13 katmanı CPU'ya almak
gecikmeyi 3,4 katına çıkardı.

## 4. Denetimde bulunan ve düzeltilenler
1. Hash doğrulaması 30 dakikalık süreye sayılmıyordu.
2. 12 ölçüm sınırı kodda yoktu.
3. Aynı etkin ayarlar iki kez ölçülecekti.
4. Sürücü oturum ortasında değişirse turlar birleştirilebilirdi.
5. Kayıtlar kullanıcı adını içeren dosya yolu yazıyordu.
6. Recovery'nin dört dosyasında program adları vardı; temiz kopyaları oluşturuldu.

## 5. Sınırlar
- Tek bilgisayar, iki model, dört oturum, 55 geçerli ölçüm.
- Bellek formülü bağımsız bir modelle sınanmadı. Çıktı kalitesi ölçülmedi.
- Özgün bir araştırma katkısı yok.
- VRAMGuard'ın native kısmı hâlâ BLOCKED.

## 6. Geliştirme süreci
Proje Claude Code desteğiyle geliştirildi. Kodun, testlerin ve belgelerin çoğunu yapay zekâ
asistanı yazdı, deneyleri de o çalıştırdı. Bahattin Böber hedefleri ve sınırları belirledi,
stratejik kararları verdi, aşamaları ve GPU oturumlarını onayladı.

## 7. Kalan işler
Zorunlu iş kalmadı.

Ayrıntı: [RELEASE_READINESS.md](RELEASE_READINESS.md). Yeni bir araştırma aşaması önerilmiyor.
