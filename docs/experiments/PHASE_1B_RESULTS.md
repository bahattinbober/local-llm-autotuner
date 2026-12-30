# Phase 1B Results

Run `20261229-115022`, 2026-12-29, option 1 (6.5 GiB limit). Measured values only.
Interpretation: [PHASE_1B_FINDINGS.md](../research/PHASE_1B_FINDINGS.md). Method:
[PHASE_1B_METHODOLOGY.md](PHASE_1B_METHODOLOGY.md).

## 1. Execution

**Status: STOPPED by a safety limit during the smoke test. 0 of 36 measurements were
made.**

- Stop reason: total dedicated GPU memory 6.51 GiB, above the 6.5 GiB limit.
- Session: 20 s, including file hash checks.
- The smoke request (64 prompt tokens) returned no timing. It is kept as an invalid
  row.
- The harness stopped only its own server. None was left running. As the method
  requires, there was no automatic retry.
- Option 2 was not authorized and was not run.

## 2. What was not measured

Prefill, decode, engine time, ranking, reversal, cliff, regret, drift, and the
behaviour of profiles N, U128 and U256: **unavailable**, not zero.

## 3. Load and effective settings (profile U512)

| Item | Value |
|---|---|
| GPU layers | 37/37 |
| Capacity, batch, microbatch | 4352, 2048, 512 |
| Flash attention | enabled (requested) |
| Load time | 7.8 s |

## 4. Memory: estimate and observation

| Part (MiB) | Estimated | Observed | Estimate − observed |
|---|---|---|---|
| GPU weights | 4644 | 4643.78 | 0 |
| KV cache | 612 | 612.00 | 0 |
| Compute buffer | ~133 | 92.26 | +41 |
| Overhead (process − buffers) | ~96 | ~68 | +28 |
| **Our process** | **~5485** | **~5416 (5.289 GiB)** | **+69 (+1.3%)** |

One process, before any deep prompt.

## 5. Memory over time

| Time (s) | Whole card (GiB) | Our process | Everything else |
|---|---|---|---|
| 0.0 | 1.055 | 0.035 | 1.019 |
| 1.5 | 1.014 | 0.035 | 0.979 |
| 2.9 | 5.700 | 4.580 | 1.120 |
| 4.4 | 6.405 | 5.274 | 1.131 |
| 5.9 | 6.496 | 5.274 | 1.222 |
| 7.3 | **6.513** | 5.289 | 1.224 |

"Everything else" is the card total minus our process. It rose by 0.245 GiB from its
lowest value. In the four 1A processes checked, it stayed between 0.91 and 0.99 GiB.
The harness does not record which programs use that memory.

Other peaks: shared GPU memory of our process 0.044 GiB; process RAM 4.75 GiB; lowest
free RAM 4.21 GiB (from about 9.2). GPU 41 °C.

## 6. Files

In `experiments/phase_1b/`: `raw/20261229-115022/` (unmodified, local only),
`manifests/` and `processed/` (redacted copies). There is no chart because there is
no performance data.
