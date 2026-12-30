# Phase 1 Mülakat Hazırlığı

## Önce kendin cevapla

1. B profili 512 token'da A'dan %7 yavaş, 8192'de %36–59 yavaş. Bu bir tersinme mi?
2. "GPU %95 dolu çalışıyor, daha hızlı olamaz." Bu cümlede ne yanlış?
3. İki tekrarda 47 ve 55 token/s ölçtün. Rapora ne yazarsın?
4. `qwen3:8b` için 8448 kapasitede f16 KV cache kaç MiB olur?

(Cevaplar en altta.)

---

### 1. Prefill neden decode'dan farklıdır?
- **Cevap:** Prefill token'ları toplu işler ve genellikle işlem gücüyle sınırlıdır.
  Decode adım adım gider ve genellikle bellek bant genişliğiyle sınırlıdır.
- **Projemizde:** A, 8192 token'da ~2.240 token/s okudu, ~75 token/s yazdı.
- **Yaygın yanlış:** "İkisi de token/s olduğu için ortalaması alınabilir."
- **Devam sorusu:** Microbatch büyütmek hangisini etkiler?

### 2. Bağlam uzadıkça decode neden yavaşlar?
- **Cevap:** Her adımda daha fazla KV cache okunur ve attention hesabı büyür. Ağırlık
  maliyeti sabit kalır.
- **Projemizde:** A'da token başına süre 9,8'den 13,4 ms'ye neredeyse doğrusal çıktı.
- **Yaygın yanlış:** "Yavaşladıysa VRAM dolmuştur." Bizde taşma yoktu.
- **Devam sorusu:** Doğrusal yavaşlamayı cliff'ten nasıl ayırırsın?

### 3. Context capacity ile context depth farkı nedir?
- **Cevap:** Capacity ayrılan yer, depth dolu kısımdır.
- **Projemizde:** Kapasite 8448'de sabitti. Bu yüzden VRAM kullanımı A ve B'de
  derinlikle değişmedi, hız değişti.
- **Yaygın yanlış:** "`-c 8192` verdim, uzun bağlamı test ettim."
- **Devam sorusu:** `llama-bench` bu ikisini neden karıştırabilir?

### 4. GPU offload performansı nasıl etkiler?
- **Cevap:** GPU'da kalmayan katmanlar sistem RAM'inden ve CPU'da işlenir. Model
  sığmıyorsa gereklidir; sığıyorsa genellikle zarardır.
- **Projemizde:** 24/37 katmanla decode 3,6–6,2 kat yavaşladı.
- **Yaygın yanlış:** "Katmanların üçte biri CPU'daysa hız üçte bir düşer." Toplam süreyi
  yavaş kısım belirler.
- **Devam sorusu:** 8 GB'a sığmayan bir modelde katman sayısını nasıl seçersin?

### 5. Model VRAM'e sığdığı hâlde neden yavaş çalışabilir?
- **Cevap:** Uygun olmayan kernel, kapalı flash attention, küçük microbatch, düşük saat
  hızı, sessizce CPU'ya düşme veya shared belleğe taşan bir buffer.
- **Projemizde:** B tamamen GPU'daydı, yine de 8192'de A'dan belirgin yavaştı.
- **Yaygın yanlış:** "Sığıyorsa hız ağırlık boyutuyla belirlenir."
- **Devam sorusu:** Bunları hangi sırayla kontrol edersin?

### 6. Neden tekrar ve ters sıra gerekir?
- **Cevap:** Tek ölçüm gürültüyü, tek sıra ise ısınma ve zaman etkisini gizler.
- **Projemizde:** Yalnızca birinci bloğa baksaydık üç profilde de prefill cliff'i
  bulduk sanırdık.
- **Yaygın yanlış:** "Aynı process'te 100 kez ölçmek yeterlidir."
- **Devam sorusu:** Güçlü bir iddia için kaç bağımsız tekrar isterdin, neden?

### 7. Token/s neden tek başına yeterli bir metrik değildir?
- **Cevap:** Prefill mi decode mu olduğunu, bağlam derinliğini, ilk token gecikmesini,
  belleği ve kaliteyi söylemez.
- **Projemizde:** TTFT'yi istemcide ölçmedik, bu yüzden hakkında iddiada bulunmuyoruz.
- **Yaygın yanlış:** "En yüksek token/s en iyi kullanıcı deneyimidir."
- **Devam sorusu:** Sohbet ve toplu özetleme için hangi metrikleri seçersin?

### 8. Correlation ile causation'ı bu deneyde nasıl ayırdın?
- **Cevap:** A ile B arasındaki fark flash attention ile birlikte değişti, ama komutlarda
  `--fit` de farklıydı. Neden demek için yalnızca tek ayarı değiştiren deney gerekir.
- **Projemizde:** Bulguyu "güçlü aday açıklama" olarak yazdık.
- **Yaygın yanlış:** "Loglar aynı görünüyor, neden kesin."
- **Devam sorusu:** Bu deneyi tek ek profille nasıl kurarsın?

### 9. Bir inference yavaşlamasını nasıl araştırırsın?
- **Cevap:** Önce yeniden üretirim. Prefill ve decode'u ayırırım. Build, sürücü, model
  hash'i ve etkin ayarları sabitlerim. GPU katmanı ile shared belleği kontrol eder, sonra
  tek değişkeni değiştiririm; build şüphesinde bisect yaparım.
- **Projemizde:** Harness hash'leri, katman sayısını ve belleği kaydediyor.
- **Yaygın yanlış:** "Önce sürücüyü güncellerim." Kanıtı yok edebilir.
- **Devam sorusu:** Yavaşlama yalnızca uzun bağlamda çıkıyorsa ne değişir?

### 10. Hipotezin desteklenmedi. Proje başarısız mı?
- **Cevap:** Hayır. Kural önceden yazıldıysa olumsuz sonuç, yanlış şeyi inşa etmeyi
  önler. Ama yalnızca test edilen koşullar için geçerlidir.
- **Projemizde:** Varsayılan ayar her derinlikte kazandı. Bellek baskısı test edilmedi.
- **Yaygın yanlış:** "Tersinme bulamadık, demek ki hiç olmaz."
- **Devam sorusu:** Hangi deney fikrini değiştirirdi?

### 11. Çalışan process'i güvenle nasıl sonlandırırsın?
- **Cevap:** Yalnızca kendi başlattığım process'i, handle'ı üzerinden. Süre sınırı ve
  çökme durumuna karşı da işletim sistemi düzeyinde bir bağ kurarım.
- **Projemizde:** Windows job object ve bağımsız watchdog kullandık.
- **Yaygın yanlış:** İsimle hepsini kapatmak; kullanıcının Ollama'sını da kapatabilir.
- **Devam sorusu:** Denetimi istekler arasında yapmak neden yetmez?

---

## Kendini değerlendirme cevapları

1. Hayır. Sıralama aynı kaldı, fark büyüdü. Tersinme için işaret değişmeli.
2. Utilization meşguliyeti gösterir, verimi değil. B de ~%94–98 meşguldü ama daha
   yavaştı.
3. İki değeri de, ortalamayı ve drift'in sınırı aştığını yazarım; hücreyi güvenilmez
   işaretlerim.
4. 1188 MiB. KV'yi belirleyen katman, KV head ve head boyutu iki modelde aynıdır.
