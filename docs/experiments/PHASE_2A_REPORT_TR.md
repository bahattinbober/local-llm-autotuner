# Phase 2A Raporu

Tarih: 2026-12-30. Yalnızca araştırma ve tasarım. Model yüklenmedi, benchmark çalıştırılmadı.

## 1. Karar: PIVOT
Uyarlanabilir, risk duyarlı bellek optimizasyonu **şimdi yapılmamalı**. Onun yerine daha dar
bir soru öneriliyor:

> Windows + AMD Vulkan'da, başka programlar GPU kullanırken yerel LLM araçlarının güvendiği
> "boş VRAM" değeri doğru mu?

Son karar proje sahibinindir.

## 2. Ne doğrulandı?
- Phase 1A 18/18, Phase 1B 0 ölçüm, Recovery 27/27: ham verilerle uyuşuyor.
- 1B'deki durma fiziksel bellek tükenmesi değildi (6,51 / 7,95 GiB).
- Harness sürücü sürümünü kaydetmiyor; ham manifest'lerin üçünde de yok.
- **Düzeltme:** "Overhead ~96 MiB" yalnızca modelin tamamı GPU'dayken yaklaşık doğru
  (53–150 MiB). Kısmi offload'da 335 ve 539 MiB ölçülmüş.

## 3. En önemli bulgu

| Durum | Diğer programların VRAM'i | Motorun bildirdiği boş VRAM |
|---|---|---|
| 1A ve 1B, eski sürücü, 8 başlatma | 929–1036 MiB | hep 7272 MiB |
| Recovery, yeni sürücü, 10 başlatma | 697–722 MiB | hep 7275 MiB |
| Şimdi, Chrome açık, yeni sürücü | 1135–1160 MiB | 7275 MiB |

Dış kullanım yaklaşık 450 MiB değişti, bildirilen değer hiç değişmedi. Bu aralıkta değer bir
ölçüm değil, sabit bir sayı gibi davranıyor.

**Neyi göstermiyor?** Bir zarar görmedik. Microsoft'a göre bütçe esas olarak bellek baskısı
altında uygulanır; yani yüksek kullanımda tepki verebilir. Hesaba göre sorun ancak dış
kullanım ~1,8 GiB'ı geçerse önem kazanır.

## 4. Rakipler

| Araç | Zaten yaptığı |
|---|---|
| llama.cpp `--fit` | Buffer'ları modeli yüklemeden hesaplar, sabit 1024 MiB pay bırakır |
| llama.cpp router | Bellek payıyla kabul ve en eski modeli boşaltma |
| Ollama | %80 kuralı ve model boşaltma |
| DaWasteh/Auto-Tuner | Windows + Vulkan için kademeli geri çekilme; pay sabit |
| MAPS, Ponder, Sizey (makaleler) | Geçmiş hatadan öğrenen paylar |

Ayrıntı: [önceki çalışmalar](PHASE_2A_PRIOR_ART.md)

## 5. Aday algoritma ve neden yapılmıyor?
Kural: *motor buffer'ları + boşta en yüksek kullanım + geçmişten öğrenilen pay ≤ bütçe*.
[Tasarım](PHASE_2A_ALGORITHM_DESIGN.md) belgelendi, ama:

- Bizim veride en fazla 169 MiB kazandırırdı: yaklaşık 1200 token bağlam.
- 1A'dan öğrenilen pay, 1B'de sınırı aşan çalıştırmayı **kabul ederdi**.
- 16 uygun gözlem yalnızca 3 oturumdan geliyor ve tek bir bilgilendirici olay var.

## 6. Sınırlar ve riskler
- Tek kart, tek makine. Makalelerin çoğu özet düzeyinde, kodlar kısmen okundu.
- Bir llama.cpp katılımcısı benzer bir düzeltmeye karşı çıkmıştı (#19991). Kod katkısı kabul
  edilmeyebilir; kanıt sunmak daha gerçekçi.
- Gerçek taşmanın yavaşlatma etkisi güvenlik kurallarımız nedeniyle test edilmeyecek:
  **UNVERIFIED** kalacak.

## 7. Uygulanabilirlik ve değer
- **Donanım:** ilk test model gerektirmez, 6,5 GiB sınırı içinde kalır.
- **Öğrenme:** Windows bellek yönetimi, Vulkan, ölçüm tasarımı, kaynak kodu okuma.
- **Kariyer:** olumsuz sonuç dahil, kanıta dayalı bir inceleme ve büyük bir açık kaynak
  projeye gerçekçi katkı yolu.

## 8. Önerilen Phase 2B
1. Sürücü ve Vulkan bilgilerini her manifest'e kaydetmek.
2. Belirli miktarda VRAM tutan küçük bir yardımcı program ve ölçüm aracı yazmak.
3. Ayrı onayla ölçmek: dış kullanım artınca bildirilen bütçe düşüyor mu?
4. **Durma kuralı:** bütçe artışın en az %80'ini yansıtıyorsa sorun yok; yön kapanır.

## 9. Kabul durumu

| Kriter | Durum |
|---|---|
| Yedi belge | Karşılandı |
| Rakip kaynak kodu | Kısmen: ilgili bölümler okundu |
| Algoritma ve değerlendirme planı | Karşılandı, uygulanmadı |
| Mevcut veriyle çevrimdışı değerlendirme | Veri yetersiz; yalnızca betimleyici hesap yapıldı |
| Bütçenin yüksek kullanımda davranışı | UNVERIFIED |

## 10. Git
Commit yok, remote yok. Önerilen mesaj: `docs: add phase 2a prior art, design and pivot decision`
