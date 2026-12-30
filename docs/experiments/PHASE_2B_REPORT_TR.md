# Phase 2B-1 Raporu

Tarih: 2026-12-30. **Durum: yazılım kapsamı tamamlandı, gerçek donanımda doğrulanmadı.**
Canlı GPU sorgusu, GPU bellek ayırması, benchmark veya model yükleme yapılmadı.

## 1. Ne geliştirildi?

| Parça | Görevi | Durum |
|---|---|---|
| Ortam kaydı | Sürücü, GPU ve Vulkan bilgilerini manifest'e yazar | Test edildi |
| `vg_probe` | Vulkan ve DXGI bellek bilgilerini okur | Derlendi; GPU'da çalıştırılmadı |
| `vg_hold` | Sınırlı miktarda VRAM tutar | Derlendi; GPU'da çalıştırılmadı |
| Telemetri katmanı | Her sayıya kaynak ve kapsam ekler | Test edildi |
| Deney akışı | Adımları, sınırları ve kaydı yönetir | Simülasyonda test edildi |
| Tepki oranı ve rapor | Sonucu hesaplar, JSON ve Markdown yazar | Test edildi |

## 2. Testler
45/45 native kontrol ve 78/78 Python testi geçti (35 yeni araç, 13 manifest ve sayaç, 30
eski harness testi). 12 kasıtlı hatadan 11'i yakalandı; kaçan durum için test eklendi.
Ayrıntı: [test raporu](PHASE_2B_TEST_REPORT.md)

**Bu testler donanımda doğru çalıştığını kanıtlamaz.**

## 3. Önemli kararlar
- **Yeni kurulum yok.** Vulkan SDK bulunmadığı için gereken küçük başlık, resmî Khronos
  kaydına göre yazıldı.
- **Bellek tutucu D3D12 kullanıyor.** Resmî başlıkları zaten kurulu ve gölgelendirici
  (shader) gerektirmiyor.
- **Watchdog yeniden yazılmadı.** Phase 1'deki koruma kullanıldı.

## 4. Karar bekleyen konu
Phase 2A planındaki 0,2 ve 0,8 eşikleri bazı durumları tanımlamıyor: tekrarlar uyuşmazsa
veya oran negatifse ne olacağı belli değil. Planı değiştirmedim. Rapor iki sonucu da verir:
plandaki kural ve önerilen korumalı kural. **Deneyden önce hangisinin asıl kural olacağı
seçilmeli.** Önerim korumalı kural.

## 5. Kalan sınırlar
- Elle yazılan Vulkan tanımlarının ilk gerçek sınavı donanım testi olacak.
- llama.cpp'nin boş bellek değeri doğrudan okunmuyor, aynı formülle hesaplanıyor.
- Başka bir program aniden VRAM alırsa watchdog yaklaşık 1,4 saniyede tepki verir.

## 6. Kabul durumu

| Kriter | Durum |
|---|---|
| Kapsam belgeli, geçmiş korunmuş | Karşılandı; 59 eski deney dosyasının hash'i aynı |
| Manifest, güvenlik ve analiz testleri | Karşılandı |
| Probe ve bellek tutucu | Uygulandı; donanım doğrulaması **UNVERIFIED** |
| Sentetik çıktılar etiketli | Karşılandı |
| GPU deneyi veya model yok | Karşılandı |

## 7. Sonraki adım
[Donanım test planı](PHASE_2B_HARDWARE_TEST_PLAN.md): önce tek okuma, sonra 256 MiB, sonra
tam deney. Yaklaşık 12–15 dakika, üst sınır 25 dakika. Ayrı onay gerekir.

Önerilen commit mesajı: `feat: add offline gpu memory diagnostics tooling (phase 2b-1)`
