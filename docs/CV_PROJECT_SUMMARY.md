# CV Project Summary

Every statement is backed by this repository: https://github.com/bahattinbober/local-llm-autotuner

## English

**Summary.** Local LLM AutoTuner is a Python command-line tool that recommends llama.cpp
settings for a local language model. It predicts GPU memory from the model file, measures
candidates within fixed safety limits and explains its choice. On the tested AMD GPU it showed
that the engine's default was already practically optimal.

- Built a dependency-free Python CLI that predicts GPU memory for llama.cpp configurations; for two Qwen3 models, predicted weights and KV cache matched 28 engine logs within 0.02 MiB.
- Implemented multi-objective selection (Pareto filtering, bounded search) that reports ties and insufficient evidence instead of unsupported speedups.
- Designed a Windows benchmark harness with admission control, a memory watchdog, time limits and process cleanup; collected 55 valid measurements on an 8 GB AMD GPU.
- Found that the recommended configuration and the engine default were practically equivalent (57 tokens/s, 1.7% memory difference), and documented the negative result.
- Wrote 58 automated tests for the tool, run on Windows and Linux, and checked them with 23 deliberately inserted faults.

## Türkçe

**Özet.** Local LLM AutoTuner, yerel dil modelleri için llama.cpp ayarı öneren bir Python komut
satırı aracıdır. GPU belleğini model dosyasından tahmin eder, adayları güvenlik sınırları içinde
ölçer ve kararını açıklar. Denenen AMD kartta motorun varsayılanının pratikte zaten en iyi
olduğunu gösterdi.

- llama.cpp ayarlarının GPU belleğini tahmin eden, bağımlılıksız bir Python CLI geliştirdim; iki Qwen3 modelinde ağırlık ve KV cache tahmini 28 motor kaydıyla 0,02 MiB içinde uyuştu.
- Pareto elemesi ve sınırlı aramayla çok amaçlı ayar seçimi uyguladım; araç, kanıt yetersizse öneri vermiyor ve beraberliği açıkça bildiriyor.
- Kabul kontrolü, bellek watchdog'u, süre sınırı ve süreç temizliği olan bir Windows benchmark altyapısı tasarladım; 8 GB'lık bir AMD GPU'da 55 geçerli ölçüm topladım.
- Önerilen ayarla motor varsayılanının pratikte eşdeğer olduğunu ölçtüm (57 token/s, %1,7 bellek farkı) ve bu olumsuz sonucu belgeledim.
- Araç için Windows ve Linux'ta çalışan 58 otomatik test yazdım; testleri 23 kasıtlı hatayla sınadım.

## Using it honestly

- The code was written with an AI assistant. Say so if asked, and use "built" only for parts you
  can explain. Start with the study order in [FINAL_LEARNING_TR.md](FINAL_LEARNING_TR.md).
- Do not claim: a faster inference engine, a new algorithm, general AMD support, users,
  GPU tests in CI (it runs offline tests only), or VRAMGuard as a working product.
- Good interview story: "The tuner could not beat the default. Here is how I know."
