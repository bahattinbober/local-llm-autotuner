# Phase 1B Methodology

**Status: option 1 (6.5 GiB limit) was authorized and STOPPED by the memory limit on
2026-12-29, before any measurement ([results](PHASE_1B_RESULTS.md)). Option 2 was not
authorized.** The text below was fixed before the run and is unchanged.
"Phase 1A"
is the completed 4B pilot ([results](PHASE_1_RESULTS.md)); its records are unchanged.

## 1. Question

Do practically meaningful ranking reversals or cliffs appear when the model uses
most of the GPU memory? This is the last planned test of the original narrow
hypothesis before a continue-or-pivot review.

## 2. Verified model and environment

| Item | Value |
|---|---|
| Model | `qwen3:8b`, already local; architecture `qwen3`; 8,190,735,360 parameters |
| Quantization | Q4_K_M; file 5,225,374,496 bytes (4.87 GiB) |
| SHA-256 | `a3de86cd1c132c822487ededd47a324c50491393e6565cd14bafa40d0b8e686f`, recomputed and equal |
| Structure | 36 layers, embedding 4096, 32 heads, 8 KV heads, head size 128 |
| Context limit, license | 40,960 tokens; Apache-2.0 |
| Engine compatibility | Same architecture name as the 4B model that ran in 1A. Loading the 8B file: UNVERIFIED until the smoke test |
| Engine, Vulkan library | Hashes unchanged since 1A (commit `868803eb5`) |
| Driver | 32.0.31044.16, unchanged |
| Prompt token IDs 1000–99,999 | All NORMAL in this file |

## 3. Memory estimate

Calculated from the file's tensor table and 1A observations; **not measured**.

| Part (MiB) | Capacity 4352 | Capacity 8448 |
|---|---|---|
| GPU weights, 37/37 layers | 4644 | 4644 |
| KV cache, 144 KiB per token | 612 | 1188 |
| Compute buffer, microbatch 512 | ~133 | ~133 |
| Runtime overhead | ~96 | ~96 |
| **Our process** | **~5485 (5.36 GiB)** | **~6061 (5.92 GiB)** |
| Desktop at inspection | 1017 | 1017 |
| **Total on the card** | **~6.35 GiB** | **~6.91 GiB** |

- The token embedding (334 MiB) stays in system RAM.
- Compute buffer: 83 MiB from 1A × 4096/2560 for the larger embedding. It is assumed
  proportional to microbatch size: about 33, 67, 133 and 266 MiB for 128, 256, 512
  and 1024. This is the least certain part.
- Overhead: 1A process total minus the buffers reported by the engine (profile A).
- The KV size per token equals the 4B model's because layers, KV heads and head
  size are equal. This was checked, not assumed.
- Desktop use varied from 0.99 to 1.23 GiB during preparation.
- System RAM: 9.2–9.3 GiB free. The mapped model file can add up to about 5 GiB
  to our process. A start therefore needs 7.5 GiB free (5 in 1A).

**Conflict found:** at capacity 8448 with full GPU placement, the estimate is above
1A's 6.5 GiB stop limit. The card has 7.95 GiB. Raising the limit needs a separate
owner decision, so there are two prepared options.

## 4. Two options

| | Option 1: within the 1A limit | Option 2: raised limit |
|---|---|---|
| Configuration file | `within-1a-limit.json` | `raised-limit.json` |
| VRAM stop limit, whole card | 6.5 GiB | **7.2 GiB** |
| Context capacity | 4352 | 8448, as in 1A |
| Depths | 512, 2048, 4096 | 512, 4096, 8192, as in 1A |
| Microbatch sizes | 128, 256, 512 | 256, 512, 1024 |
| Expected total VRAM | 6.25–6.35 GiB | 6.85–7.05 GiB |
| Main weakness | Little closer to the limit than 1A; no 8192 depth | About 0.9 GiB from the physical limit |

**Recommended: option 2.** It matches 1A's capacity and depths, and it comes close to
the engine's own default reserve of 1024 MiB. Option 1 will probably leave the memory
question INCONCLUSIVE. Neither option causes an overflow on purpose, so neither tests
behaviour *after* memory has run out.

Microbatch 1024 is only in option 2 because its larger buffer leaves too little
margin under 6.5 GiB.

## 5. Profiles

| Profile | Settings | Role |
|---|---|---|
| N | Engine defaults, `--fit on` | Practical reference; the engine's choice is recorded |
| U*x*, three sizes | Full GPU, flash attention on, batch 2048, 8 threads, `--fit off`, microbatch *x* | Controlled comparison: only the microbatch differs |

If the log shows that N resolves to the same settings as U512, N–U512 is an
**A/A comparison**: the difference between two equal setups estimates the noise.

Rejected: flash attention off (an artificial slowdown for this purpose); partial
offload (3.6–6.2 times slower in 1A); KV cache in RAM and KV quantization (they
change placement or output quality, not one performance setting); another model
(download).

## 6. Workload and order

- 128 generated tokens, greedy, end-of-text ignored, no prompt cache, one request at
  a time, localhost only. Seeded random token prompts, equal for all profiles in a
  block. Quality is not evaluated.
- 4 profiles × 3 depths × 3 blocks = **36 measured requests**, one fresh process per
  profile and block (12), plus 24 warm-ups and 1 smoke test.
- **Warm-up, the same for every process:** the deepest prompt, then 512 tokens, 16
  generated tokens each. Recorded separately and never used as results. In 1A a
  single 512-token warm-up preceded an unstable measurement; the cause is still
  unknown.
- No profile and no depth repeats a position across the three blocks:

| Block | Profile order (option 2 / option 1) | Depth order |
|---|---|---|
| 1 | N, 256, 512, 1024 / N, 128, 256, 512 | shallow, deep, middle |
| 2 | 512, 1024, N, 256 / 256, 512, N, 128 | middle, shallow, deep |
| 3 | 1024, 512, 256, N / 512, 256, 128, N | deep, middle, shallow |

## 7. Telemetry

As in 1A, plus GPU temperature, clocks and board power, read through the AMD driver
library that is already installed. Read-only, nothing installed. Checked on the idle
machine: 41 °C, 22 W. Chip-only power is not supported and is recorded as
unavailable. Samples are about 1.4 s apart, so short requests may have only one.

## 8. Decision rules

Unchanged from 1A: margin 10%, κ ≥ 1.5, drift limit 10%.

Adaptation to three blocks, fixed now:

- **Candidate reversal:** opposite sign at the shallowest and deepest depth, ≥ 10% at
  both, in **all three** blocks.
- **Candidate cliff:** κ ≥ 1.5 in **all three** blocks, using the three tested depths.
- **Drift:** (maximum / minimum − 1) over the three blocks above 10% marks the cell
  as unreliable. For two blocks this gives the same decision as the 1A rule.
- A stopped run with fewer than three complete blocks cannot produce a candidate.
- A profile that does not fit is a feasibility difference, not a reversal.

A block-dependent flip is *measurement instability*. A growing gap or a slowdown with
κ near 1 is *smooth degradation*. Neither is a reversal or a cliff.

## 9. Predictions, written before the run

1. KV cache: exactly 612 or 1188 MiB. GPU weights: 4644 MiB.
2. Process GPU memory within 5% of the estimate.
3. N resolves to 37/37 layers, flash attention on, microbatch 512.
4. Decode is nearly equal for all microbatch sizes, because one token is processed
   per step. **A decode reversal is therefore unlikely by design.**
5. Prefill differs with microbatch size, more at deeper prompts.

## 10. Stop conditions

Total dedicated VRAM above the option's limit; shared GPU memory of our process
\> 0.5 GiB (2 in 1A); free RAM < 2 GiB; load > 120 s; request > 240 s; telemetry
silent for 20 s; unexpected GPU layers or capacity; session > 30 min; Ctrl+C.

Each process starts only with ≤ 1.1 GiB VRAM in use, ≥ 7.5 GiB free RAM and ≤ 10%
background GPU use. If this does not happen within 3 min, the session stops and names
the reason. No other program is closed, and there is no automatic retry.

## 11. Duration

About 10–14 min. Estimated by scaling 1A speeds by model size; not measured. Hard
limit: 30 min.

## 12. Harness changes since 1A

Several warm-up steps, per-experiment output folders and authorization phrases, GPU
sensors, three-block rules, "record the engine's choice" for N, and waiting for free
memory before a start. The 1A analysis output is byte-identical after the change. 26
tests pass; they do not prove that the 8B model runs.

## 13. Limits known in advance

One model, machine and engine; three repetitions (no significance claims); no
quality measurement; no client-side time to first token. A larger model also changes
compute cost, so differences from 1A must not be attributed to memory pressure alone.

## 14. Commands

```
cd experiments/phase_1
python harness.py --config ../phase_1b/configurations/<option>.json plan
python harness.py --config ../phase_1b/configurations/<option>.json run --authorize "<phrase>"
```
