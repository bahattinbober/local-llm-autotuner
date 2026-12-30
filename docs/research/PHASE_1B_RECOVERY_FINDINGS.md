# Phase 1B Recovery Findings

Based on [PHASE_1B_RECOVERY_RESULTS.md](../experiments/PHASE_1B_RECOVERY_RESULTS.md).

## Conclusion

**No candidate reversal and no candidate cliff** in 27 valid measurements. This is further
evidence against the hypothesis, but only for microbatch size, one model and at most 2048
tokens. **The memory-boundary question stays open:** the card peaked at 5.77 of 7.95 GiB.

## Findings from the run

### R1. Microbatch size barely matters here
- **Observation:** decode differs by at most 1.4%, engine time by at most 1.7%. U128 is
  4–8% slower than U512 in prefill, in every block.
- **Interpretation:** below the 10% margin, so no practical winner. The small prefill
  loss is consistent and probably real.
- **Limit:** a longer prompt gives prefill more weight; not tested.

### R2. A small order change exists, but it is not a reversal
- **Observation:** U512 is 0.0–0.6% slower than U128 in engine time at 512 tokens and
  1.5% faster at 2048.
- **Interpretation:** U128 decodes slightly faster and U512 reads the prompt faster; the
  longer prompt shifts the balance. It is evidence that the mechanism exists, and equally
  that its cost here is negligible: regret is 0%.

### R3. The memory estimate held again
- **Observation:** estimate 5.035 GiB, observed peak 5.062 GiB (+0.5%), with a new driver
  and after deep prompts. KV cache exact at 324 MiB.
- **Limit:** same model as 1B; the large, exactly known weights hide component errors.

### R4. The admission rule was not put under stress
- **Observation:** memory outside our process varied by only 0.025 GiB during the measured
  processes. The run would also have passed without the 0.35 GiB margin.
- **Interpretation:** a successful run does not show that the rule or the margin is right.

### R5. The first request after loading is slow
- **Observation:** decode about 29 tokens/s, then about 57 from the second request on.
- **Interpretation:** a tuner that times the first request would measure warm-up. Clock
  ramp-up or shader preparation are possible causes; neither was tested.

## Predictions from the methodology

| Prediction | Outcome |
|---|---|
| KV cache 324 MiB | Confirmed |
| Process memory within 5% | Confirmed (+0.5% at the peak) |
| Decode nearly equal | Confirmed (at most 1.4%) |
| Prefill slower with smaller microbatches | Confirmed for 128; 256 and 512 are not clearly different |

## Comparison with 1A

Speeds must not be compared: the model, capacity, depths and now the driver differ.

## Pre-run findings (2026-12-29)

1. GPU memory outside our process varied by 0.17 GiB on an idle machine. Observed once,
   for 58 s, with several programs open.
2. In seven 1A loads the external rise was at most 0.08 GiB, so a rise of about 0.2 GiB
   is not a normal effect of loading in our data. The model and conditions differed.
3. The source is not established; the per-process counters are inconsistent with the
   card total.
4. The 1.3% memory prediction error comes from one process, one capacity and no deep
   prompt. It is not a general accuracy figure.

## Alternative direction: risk-aware dynamic GPU memory budgeting

**Status: idea only. Not started, not novel by claim, not validated.**

| Question | What our data says |
|---|---|
| Can external variation be estimated before inference? | One 58 s observation showed a similar size (0.17) to the later problem (0.245). Far too little to answer |
| Can admission improve reliability without wasting VRAM? | Open. Our rule rejects capacity 4352, which uses 0.28 GiB more; the cost of caution is real |
| Can model prediction and workload uncertainty be combined? | KV cache exact in two models; process growth during deep prompts was seen in 1A |
| Can recommendations adapt to changing resources? | Not studied |
| Fewer failures than with a fixed margin? | Not studied; needs many controlled runs |

**Before any work:** a new prior-art review. The engine's own `--fit` already keeps a
reserve (1024 MiB by default) and reads free memory at load time. It is the first
baseline. Admission control and safety margins are established ideas in operating
systems and cluster schedulers.

## Decision after the recovery run

| Outcome | Recommendation to consider |
|---|---|
| Reversal or cliff in all three blocks | A: a small confirmation of the original hypothesis |
| No reversal | B, or C; the original direction then has no supporting evidence |
| Refused or stopped again | Strategic review; no further recovery |

**Outcome: second row, no reversal.** The recommendation is B, starting with a prior-art
review only and no benchmark. Its own evidence is thin (see R4), so the review may end it.
C has one new argument: the driver changed while the engine and model files did not, so
repeating 1A would give a before/after comparison. It would be confounded by the quieter
machine and the different day.

A: original hypothesis. B: risk-aware memory prediction. C: AMD/Vulkan regression
detection. D: end or redesign. The owner decides.
