# Phase 1 Results

Run `20261229-111837`, 2026-12-29. Measured values only; interpretation is in
[PHASE_1_FINDINGS.md](../research/PHASE_1_FINDINGS.md), method in
[PHASE_1_METHODOLOGY.md](PHASE_1_METHODOLOGY.md).

## 1. Execution

- Status: complete, 4 min 18 s, no stop condition reached.
- 18 of 18 measured requests valid; 6 warm-ups and 1 smoke test. No retries, no
  exclusions.
- Background GPU use during measurements: at most 5.3% (limit 10%).
- All servers were stopped. Their exit code 1 comes from our termination.

## 2. Effective settings reported by the engine

| | A | B | C |
|---|---|---|---|
| GPU layers | 37/37 | 37/37 | 24/37 |
| Flash attention | auto → enabled | disabled | enabled (requested) |
| Capacity, batch, microbatch | 8448, 2048, 512 | same | same |
| Threads | 8 | 8 | 8 |
| `--fit` | on | off | off |
| GPU model buffer (MiB) | 2375.91 | 2375.91 | 1630.57 |
| KV cache, GPU / CPU (MiB) | 1188 / 0 | 1188 / 0 | 759 / 429 |
| GPU compute buffer (MiB) | 83.26 | 576.51 | 102.88 |

## 3. Decode, tokens/s

| Depth | A | B | C |
|---|---|---|---|
| 512 | 100.7, 103.2 → **102.0** | 93.9, 96.6 → **95.2** | 28.3, 28.6 → **28.5** |
| 4096 | 86.7, 87.1 → **86.9** | 75.4, 76.1 → **75.7** | 17.6, 17.3 → **17.5** |
| 8192 | 74.9, 74.7 → **74.8** | 47.0, 54.8 → **50.9** | 11.8, 12.3 → **12.1** |

Each cell: block 1, block 2 → mean. With two values, mean and median are equal.

## 4. Prefill, tokens/s (average over the whole prompt)

| Depth | A | B | C |
|---|---|---|---|
| 512 | 2201, 2986 → **2593** ⚠ | 2029, 2701 → **2365** ⚠ | 927, 1470 → **1199** ⚠ |
| 4096 | 2719, 2369 → **2544** ⚠ | 2065, 1885 → **1975** | 1376, 1301 → **1338** |
| 8192 | 2133, 2344 → **2238** | 1385, 1532 → **1458** ⚠ | 1188, 1145 → **1167** |

⚠ = block-to-block change above the 10% drift limit; unreliable. In decode, only
B at 8192 exceeds it (+16.6%).

## 5. Engine time per request (prefill + 128 tokens), s

| Depth | A | B | C |
|---|---|---|---|
| 512 | 1.49, 1.40 | 1.60, 1.50 | 5.04, 4.78 |
| 4096 | 2.97, 3.19 | 3.67, 3.84 | 10.18, 10.49 |
| 8192 | 5.54, 5.19 | 8.62, 7.66 ⚠ | 17.62, 17.49 |

The client-measured time was at most 24 ms longer. Server load: 4.2–5.5 s, and
7.1 s for the smoke test. Time to first token at the client was not measured.

## 6. Memory (peaks)

| | A | B | C |
|---|---|---|---|
| Dedicated GPU memory, our process (GiB) | 3.66 | 4.19 | 2.96 |
| Shared GPU memory, our process (GiB) | 0.03 | 0.05 | 0.03 |
| Process RAM (GiB) | 2.54 | 2.57 | 2.96 |

Highest total dedicated memory, all programs: 5.14 GiB of 7.95. Lowest free RAM:
5.79 GiB. Process RAM includes memory-mapped model pages. Sampling about every
1.4 s: short requests have only one sample.

## 7. Pre-registered decisions

Advantage of the first profile, block 1 / block 2:

| Pair, metric | At 512 | At 8192 | Candidate reversal |
|---|---|---|---|
| A–B decode | +7.2% / +6.9% | +59.2% / +36.3% | No |
| A–B prefill | +8.5% / +10.5% | +54.0% / +53.0% | No |
| A–B engine time | +7.4% / +7.3% | +55.6% / +47.6% | No |
| A–C decode | +256% / +261% | +532% / +509% | No |
| A–C prefill | +138% / +103% | +80% / +105% | No |
| A–C engine time | +237% / +241% | +218% / +237% | No |
| B–C, descriptive | B faster in every metric | B faster in every metric | No |

- **Ranking at every depth and metric: A > B > C.**
- **Regret of choosing at 512 tokens: 0%.** A is the best profile at both depths.

Cliff ratio κ (candidate only if ≥ 1.5 in both blocks):

| | A | B | C |
|---|---|---|---|
| Decode | 1.00 / 0.99 | 1.31 / 1.12 | 1.04 / 0.97 |
| Prefill | 1.74 / 0.82 | 1.52 / 0.91 | 2.59 / 1.00 |

**No candidate cliff.** The high prefill values appear only in block 1, where the
unreliable 512-token cell enters the straight line.

## 8. Chart

![Decode, prefill, engine time and GPU memory by context depth](../../experiments/phase_1/plots/20261229-111837.svg)

## 9. Files

In `experiments/phase_1/`: `raw/20261229-111837/` (unmodified engine logs,
telemetry and rows; local only), `manifests/` (redacted manifest, order, hashes),
`processed/` (statistics and redacted rows), `plots/`.
