# Phase 1B Recovery Methodology

**Status: EXECUTED on 2026-12-30 after owner authorization; see
[PHASE_1B_RECOVERY_RESULTS.md](PHASE_1B_RECOVERY_RESULTS.md).** The design below was fixed on
2026-12-29 before any recovery measurement and was not changed. The stopped run is documented in
[PHASE_1B_RESULTS.md](PHASE_1B_RESULTS.md) and stays unchanged.

## 1. Why the previous run stopped

It crossed our own 6.5 GiB limit on a card with 7.95 GiB. This was not physical memory
exhaustion, a driver crash or a hardware fault.

| Evidence | Value |
|---|---|
| Our process: estimate / observed | 5485 / 5416 MiB (+1.3%) |
| Rise of memory outside our process, 1B load | +0.21 GiB from the reading before the start; +0.245 GiB from the lowest value |
| Same rise in seven 1A loads | at most +0.08 GiB |
| Idle machine now, no inference, 58 s | 1.06 to 1.23 GiB (+0.17 GiB) |

- **Root cause (design):** the start gate accepted a low momentary value and allowed 1.1
  GiB. With the 5.36 GiB estimate, 0.04 GiB remained below the limit.
- **External variation happens without us:** the idle observation shows it. It does not
  prove that the 1B rise had the same origin.
- **Which program: NOT ESTABLISHED.** Per-process counters exist but are not reliable
  here: they added up to 3.12 GiB while the card reported 1.05 GiB. They are recorded
  as a hint only.

## 2. Admission rule

```
projected peak of our process + highest idle use + margin <= 6.5 GiB
```

| Term | Value | Basis |
|---|---|---|
| Projected process | 5.035 GiB | Weights 4643.78 + KV 324 + compute 92.26 + overhead 96 MiB |
| Highest idle use | measured | Maximum over 60 s, directly before the first load |
| Margin | 0.35 GiB | 0.245 for the largest external rise seen + ~0.10 for prediction error, peaks between samples, and growth in deep prompts |

- **No double counting:** idle use covers what is already there. The margin covers a
  *later* rise and our own error. The two may overlap if the idle maximum already
  contains a spike; this makes the rule stricter and is accepted.
- Overhead uses 96 MiB (1A, after deep prompts), not the 68 MiB seen before any deep
  prompt in 1B.
- The compute buffer is the 1B value for microbatch 512; smaller sizes need less.
- Fewer than 20 valid samples means refusal. A refusal loads nothing.
- Every process start also needs ≤ 1.115 GiB in use (6.5 − 5.035 − 0.35), taken as the
  maximum of three samples.
- The margin is an engineering assumption, not a statistical guarantee. The rise is
  known from few observations.
- Allocated buffers are a request. The driver and Windows decide what is resident in
  VRAM at any moment.

## 3. Capacity decision

| Capacity | KV cache | Process | Idle use allowed | Decision |
|---|---|---|---|---|
| 4352 | 612 MiB | 5.316 GiB | ≤ 0.834 GiB | Rejected: the lowest idle level seen in 1A or 1B is about 0.91 GiB |
| **2304** | 324 MiB | 5.035 GiB | ≤ 1.115 GiB | **Selected** |

Still 37/37 GPU layers, f16 KV cache and the same weights. The 6.5 GiB limit and the
watchdog are unchanged.

## 4. Idle measurement during preparation

`assess-20261229-120440`, 42 samples in 58 s, nothing loaded. Chrome and other programs were open.

| | GiB |
|---|---|
| Minimum / median / maximum VRAM | 1.060 / 1.062 / 1.233 |
| Variation | 0.173 |
| Lowest free RAM | 8.74 |
| Projected total with margin | 6.618 |
| **Admitted at 6.5 GiB?** | **No** |

Mean background GPU use: 5.0%. The run needs a quieter machine. The measurement is
repeated automatically at the start.

## 5. Experiment

- **Profiles:** U128, U256, U512. Only the microbatch differs. Batch 2048, flash
  attention on, 8 threads, `--fit off`.
- **Engine defaults are not included** to keep three profiles. U512 uses the default
  microbatch, but equality with the automatic choice is unverified for this model.
- **Depths:** 512, 1024, 2048 tokens, 128 generated. The deepest request uses 2176 of
  2304.
- **27 measured requests:** 3 × 3 × 3 blocks, 9 processes, 18 warm-ups, 1 smoke test.
- **Warm-up for every process:** 2048, then 512 tokens, 16 generated each.
- **Order:** each profile and depth takes every position once.

| Block | Profiles | Depths |
|---|---|---|
| 1 | 128, 256, 512 | 512, 2048, 1024 |
| 2 | 256, 512, 128 | 1024, 512, 2048 |
| 3 | 512, 128, 256 | 2048, 1024, 512 |

## 6. Decision rules

Unchanged: margin 10%, κ ≥ 1.5, drift 10%, all three blocks must agree. Shallowest and
deepest are now 512 and 2048 tokens.

**Predictions:** KV cache 324 MiB; process memory within 5% of 5.035 GiB; decode nearly
equal for all profiles, since one token is processed per step; prefill slower with
smaller microbatches. At 512 tokens U512 needs one microbatch, U128 four.

## 7. Resources and stop conditions

- Expected card total: about 6.0–6.15 GiB; with a 0.245 GiB rise at most ~6.4 GiB.
- Free RAM: 7.5 GiB needed at each start; expected low point about 4 GiB; stop at 2 GiB.
- Expected time: 7–10 min, estimated. Hard limit: 25 min.
- Other stop conditions as in [Phase 1B](PHASE_1B_METHODOLOGY.md), section 10.
- **One attempt.** If it is refused or stopped, there is no further recovery without a
  strategic review.

## 8. Limits known in advance

- **This cannot answer the original memory-boundary question.** The card stays near 6.1
  of 7.95 GiB, against 5.14 in 1A, and 2048 tokens is not a long context. A negative
  result adds evidence only for these conditions; the boundary question stays open.
- One model, machine and engine; three repetitions; no quality measurement.

## 9. Harness changes

`assess` command, admission check before the first load, maximum of three samples at
each start, external-program hint. 30 tests pass; the 1A analysis is byte-identical. The
tests do not prove that inference works.

```
cd experiments/phase_1
python harness.py --config ../phase_1b_recovery/configurations/recovery.json assess
python harness.py --config ../phase_1b_recovery/configurations/recovery.json run --authorize "PHASE 1B RECOVERY BENCHMARK ON"
```
