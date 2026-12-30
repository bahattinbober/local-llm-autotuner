# Phase 1B Findings

Based on [PHASE_1B_RESULTS.md](../experiments/PHASE_1B_RESULTS.md).

## Recommendation: INCONCLUSIVE

The run stopped before any performance measurement. It gives **no evidence for or
against** ranking reversals or cliffs. The 1A result (NO-GO under its own conditions)
is unchanged.

## Findings

### F1. The 8B model loads fully on the GPU
- **Observation:** 37/37 layers, capacity 4352, 5.29 GiB for our process.
- **Limit:** no completed request, so correct generation and speed are unknown.

### F2. Our own memory estimate was accurate
- **Observation:** 1.3% above the observation. KV cache and weights matched; the
  compute buffer was overestimated by 41 MiB.
- **Confidence:** high for weights and KV cache, moderate for the total: one process,
  one configuration, no deep prompt.

### F3. Memory outside our process caused the limit to be crossed
- **Observation:** it rose from 0.98 to 1.22 GiB while the model loaded. At its
  starting level the total would have been about 6.27 GiB.
- **Plausible explanation:** other GPU programs. Chrome was running, and idle checks
  before the run already varied between 1.03 and 1.27 GiB.
- **Alternatives:** driver memory that is not counted under our process. No per-program
  record exists, so the cause is not established.

### F4. The plan's safety margin was too small
- The start gate allowed 1.1 GiB of other use. With an estimated 5.36 GiB for us, only
  0.04 GiB remained below the limit in the worst allowed case. The observed variation
  was about six times larger.
- This is a design error in the experiment plan, not a hardware fault. The variation
  was known before the start and should have been part of the calculation.
- The limit worked as intended. It should not be raised merely to make the run pass.

## Predictions from the methodology

| Prediction | Outcome |
|---|---|
| KV cache 612 MiB, weights 4644 MiB | Confirmed for one process |
| Process memory within 5% | Confirmed for one process (1.3%) |
| N resolves to full GPU, microbatch 512 | Not tested |
| Decode nearly equal across microbatch sizes | Not tested |
| Prefill differs with microbatch size | Not tested |

## Ways to continue

| Option | Expected total VRAM | Assessment |
|---|---|---|
| Repeat option 1 with Chrome and other GPU programs closed | ~6.2–6.3 GiB | Feasible; still far from the physical limit, so a weak test of the memory question |
| Option 2 (7.2 GiB limit), same programs closed | ~6.8–6.95 GiB | Feasible; better test. With Chrome open it could stop the same way |
| Pivot now | – | Defensible after 1A, but the memory question stays open |

The totals use the observed process size, 576 MiB more KV cache for option 2, and
0.9–1.0 GiB for other programs. **Recommended:** option 2 with those programs closed
and a start gate of at most 1.0 GiB. It needs a new authorization.

## Alternative directions, if the owner prefers to pivot

| Direction | Evidence so far | Weakness |
|---|---|---|
| Architecture-aware memory prediction | KV cache exact for two models; 8B process total within 1.3%. F3 shows that other programs matter as much as our own estimate | Two similar models; many tools already estimate memory |
| AMD/Vulkan regression detection | Harness, hashes and sensors exist | No regression observed; needs several engine builds |
| Reproducible measurement protocol | 1A: unstable short prefill and a false-cliff risk. 1B: desktop variation can end a run | Less algorithmic; prior art not reviewed for this topic |

None has been started. If we pivot, a combination of the first and third has the most
support from our own data: predicting whether a configuration *stays* within a limit
while other programs use a varying amount.
