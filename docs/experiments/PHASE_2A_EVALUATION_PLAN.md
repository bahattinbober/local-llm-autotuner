# Phase 2A Evaluation Plan

Plan only; nothing here is authorized. Part A is the safe test of the narrower question
recommended in the [decision](PHASE_2A_DECISION.md). Part B applies only if the algorithm
is ever built.

## 1. Is the Phase 1 data sufficient? No

| Need | Available |
|---|---|
| Independent sessions | 3, on two days |
| Processes with full offload | 16, strongly correlated within a session |
| Runs over the 6.5 GiB budget | 1, censored by the watchdog |
| Sessions per driver | 2 old, 1 new |
| Real out-of-memory failures | 0, and we will not provoke any |

Chronological replay by hand calculation, using only earlier sessions for the learned rule:

| Rule | Decisions | Admitted | Admitted, then over budget |
|---|---|---|---|
| Static estimate + 96 MiB | 16 | 16 | 1 |
| Rolling maximum of past sessions | 11 | 11 | 1 |
| Fixed 96 + 358 MiB | 16 | 15 | 0 |

This is **not a comparison of quality**. All differences come from one event, and the fixed
margin was chosen *after* that event, so its success is data leakage. It only shows that the
data cannot rank the methods.

## 2. Part A: does reported free memory follow external use?

**Question.** On this machine, does the Vulkan budget fall when another process holds VRAM?

| Item | Plan |
|---|---|
| Method | A small helper process of ours holds a known amount of VRAM; read Vulkan budget, DXGI budget and the adapter counter |
| Steps | 0, 0.5, 1, 2, 3 and 4 GiB, up and down, three repetitions |
| Safety | Total dedicated memory ≤ 6.5 GiB at every step, checked before each allocation; no compute load; time limit; helper ends with the harness |
| Model | None |
| Control | The helper's memory must appear in the adapter counter, otherwise the step is invalid |

Response ratio at each step: ρ = (fall of the budget) / (rise of the adapter counter).

| Outcome at the largest valid step, all repetitions | Meaning |
|---|---|
| ρ ≥ 0.8 | The engine sees external use when it matters. **Stop: no gap** |
| 0.2 < ρ < 0.8 | Partial reaction; describe it, then decide |
| ρ ≤ 0.2 | Gap confirmed for this card and driver. Continue with A2 |

**A2, only after ρ ≤ 0.2.** Use llama.cpp's `llama-fit-params`, which predicts without
allocating weights, to record what `--fit` *would* choose while the helper holds memory.
Compare the chosen total with physical capacity. The chosen configuration is **not loaded**.
The tool is not installed; it needs an approved download of an official release.

**What Part A cannot show:** the slowdown after a real overflow. Provoking that violates the
project's safety rules, so it stays UNVERIFIED here.

## 3. Part B: comparing admission rules

| Baseline | Fair comparison? |
|---|---|
| A. Fixed margin | Yes |
| B. Static estimate, no margin | Yes, as a lower bound |
| C. Rolling maximum of external use | Yes. **The baseline to beat**: simple and strong |
| D. llama.cpp `--fit` | Only partly. It *changes* the configuration to fill memory; we *accept or reject* a fixed one. Compare its yes/no answer for a fixed configuration, with the same margin and the same free value |
| E. Other tuners | Only their rules, re-stated (e.g. Najafu's max(512 MiB, 10%)). Comparing whole tools would mix memory and speed goals |
| F. Candidate algorithm | Yes |

All rules get the same M(c), the same observation window and the same budget B.

### Three events that must stay separate

| Event | Definition |
|---|---|
| Predicted unsafe | U(c) > B: a statement of the rule |
| Budget violation | Measured total > B: our own safety line; the 1B case |
| Hardware failure | Allocation error, device lost, or a spill into shared memory |

### Metrics

| Metric | Definition |
|---|---|
| Prediction MAE | Mean of \|predicted − observed peak\| |
| Maximum underestimation | Largest observed − predicted |
| Unsafe admission rate | Budget violations / admitted runs |
| Unnecessary rejection rate | Rejected but would have fitted / rejected. Observable only when a rejected run is executed under a higher safe limit; otherwise **unknown** |
| Admission rate | Admitted / requested |
| Memory use | Observed peak / B for admitted runs |
| Calibration | Observed miss rate against α, with an exact binomial interval |
| Overhead | Observation time + prediction time |

For reference: with zero violations in *n* independent runs, the 95% upper bound of the
violation rate is about 3/n. Showing "below 5%" needs about 60 independent sessions.

### Rules against self-deception

- Split by time and by whole session; never randomly by process.
- Keep drivers apart. Fix α, m₀ and B before the test period.
- Keep stopped and refused runs, with their reason.
- Synthetic traces may test the *code*, are labelled SYNTHETIC, stored separately, and never
  mixed with measurements or used as hardware evidence.

A background trace (adapter counter only, no model) could collect many real sessions cheaply
during normal use. It needs approval, because it runs unattended and records usage patterns.
