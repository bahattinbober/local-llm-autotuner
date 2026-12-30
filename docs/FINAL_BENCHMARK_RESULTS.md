# Final Benchmark Results

Session of 2026-12-30, authorized once by the owner. Evaluation frozen beforehand in
[D-041](decisions/DECISION_LOG.md).

## Result: practical equivalence

**The recommended configuration is not faster than what the engine chooses by itself.** It uses
87 MiB (1.7%) less GPU memory, which is below the 5% threshold. Keeping the default is just as
good for this model and workload.

| ID | Setting | n | Decode tok/s | Prefill tok/s | End-to-end ms | Process MiB |
|---|---|---|---|---|---|---|
| `c1bc2ae1` | Baseline: engine chooses | 3 | 57.0 [56.9–57.1] | 2351 [2348–2353] | 2672 [2668–2675] | 5193 |
| `cb1c8560` | Microbatch 512 | 1 | 57.0 | 2349 | 2674 | 5193 |
| `c8bd785f` | Microbatch 256, **recommended** | 3 | 57.0 [57.0–57.0] | 2362 [2352–2371] | 2668 [2662–2678] | 5106 |
| `c7ea0c20` | Microbatch 128 | 3 | 57.1 [57.1–57.1] | 2210 [2203–2215] | 2693 [2688–2696] | 5075 |

Mean [lowest–highest]. End-to-end is the time seen by the client. The ranges are not
confidence intervals, and no statistical significance is claimed.

## Findings

- **Same settings:** for the baseline the engine reported 37 of 37 layers, batch 2048,
  microbatch 512, flash attention on, 8 threads and the same buffers as `cb1c8560`. The tool
  recognized this and did not repeat it. The two single values differ by 0.2% or less.
- **Largest speed effect:** microbatch 128 reads the prompt 6% slower. Also below the 10%
  threshold.
- **Recommendation:** acceptable, but only a tie-break. All three goals end in a tie. The tool
  says so and says that the default is equally good.
- **Bounded search:** 10 instead of 12 measurements, only because of the identical settings.
  No candidate was clearly worse.
- **Memory prediction:** 15 to 64 MiB above the measured peak, never below. Same model as used
  to build the formula, so this is not independent validation.

## Conditions

| Item | Value |
|---|---|
| Hardware | Radeon RX 9060 XT 8 GB, Ryzen 7 5700X, 16 GB RAM, Windows 11 |
| Driver, engine | 32.0.32031.5009; llama.cpp `868803eb5`, Vulkan; file hashes verified in every round |
| Model | `qwen3:8b`, Q4_K_M, SHA-256 `a3de86cd…b8e686f` |
| Workload | Context 2304, prompt 1024 random tokens, 128 generated, temperature 0, seed 1 |
| Method | New process per measurement; one warm-up; order reversed in round 2; same prompt in every round |
| Fixed by us for all | Context, one slot, f16 KV cache, no prompt cache, no speculation. The baseline is therefore **not the untouched engine default** |

## Safety

| Item | Measured | Limit |
|---|---|---|
| Peak GPU memory, all programs | 5.83 GiB | 6.5 GiB |
| Lowest free RAM | 5.96 GiB | 2 GiB |
| Projection at admission, with margin | 6.19 GiB | 6.5 GiB |
| Duration | 8 min 10 s | 30 min |
| Measurements | 10 valid, 0 invalid | 12 |

No safety event. No engine process remained and no model was loaded afterwards. The server's
exit code 1 is the normal effect of ending it from outside.

## Not shown

Other models, longer prompts, larger contexts, parallel requests, other days, other hardware.
Output quality was not evaluated. Telemetry gives only one or two samples per 2.7 s request;
memory is allocated at load, so the peak is still visible.

## Data

Published: [manifest](../experiments/mvp_validation/manifest.json),
[rows](../experiments/mvp_validation/rows.jsonl) and one assessment and manifest per round,
without program names and local paths. Originals: `runs/validation-1/`, local only.

| Original | SHA-256 |
|---|---|
| Combined rows | `182d34a4c9cf4eac43ac983b1d023a13f7f8801987809ed3d14b3ae1e9e12a3f` |
| Round 1 | `06bc3a9ff0f529111d6768702494015bcfe54824fd8ce7f4f5a86a37f0529501` |
| Round 2 | `a3b40410baf077583c1f08158bec2e4bbae7db30e51de51cdefe7cce6cdfde34` |
| Round 3 | `a9229a4de0a351e7363643ec42e2ed77bf7684bb834e0645523e38a55ad59fda` |

```
python -m autotuner recommend --results mvp-validation --prompt 1024
```
