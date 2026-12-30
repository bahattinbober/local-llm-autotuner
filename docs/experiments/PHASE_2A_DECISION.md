# Phase 2A Decision

2026-12-30. State: **recommendation; the owner decides.**

## PIVOT

Do not build the adaptive risk-aware memory optimizer now. Turn to a narrower question:

> On Windows with AMD Vulkan, can the free GPU memory that local LLM tools rely on be
> trusted when other programs use the GPU?

## Why not GO for the original proposal

| Reason | Evidence |
|---|---|
| Prediction is already solved in the engine | `--fit` measures its own buffers with a `no_alloc` pass |
| Admission control exists | llama.cpp router margin (#21231), Ollama scheduler |
| Adaptive calibrated margins exist | MAPS, Ponder, Sizey |
| The possible gain is small here | At most 169 MiB, about 1200 tokens |
| Learning would have failed in the only relevant case | A margin learned from 1A admits the 1B run |
| Not testable soon | 3 sessions; about 60 independent ones for a 5% claim |

**NO-GO** would be too strong: the search revealed a concrete open point. **CONDITIONAL GO**
would suggest that more data is all the original idea needs, but its benefit is also small.

## Why the narrower question is credible

- **Own evidence:** reported free memory stayed at 7275 MiB while external use ranged from
  697 to about 1150 MiB, and at 7272 MiB in all eight starts with the old driver.
- **External evidence:** the same symptom, with an 18-fold slowdown, is reported for CUDA on
  Windows in #35752 (open). We found no equivalent analysis for AMD Vulkan.
- **Reach:** llama.cpp `--fit`, its router, Ollama and Auto-Tuner use this value.
- **Feasible and cheap:** the first test needs no model.

## Evidence against it

- A constant budget without memory pressure is documented Windows behaviour. It may react at
  higher load; then there is no gap.
- The default 1024 MiB margin hides the effect up to about 1.8 GiB of external use
  (calculated). All our readings were below that.
- A llama.cpp contributor already rejected the obvious fix in principle (#19991). A code
  contribution may not be accepted.
- One card and one machine.

## Stop rule

If the budget follows external use (ρ ≥ 0.8 in the [plan](PHASE_2A_EVALUATION_PLAN.md)),
report the negative result and end this direction.

## Proposed Phase 2B

1. Record driver version, Vulkan version, heap size and budget in every manifest, with tests.
2. Write the helper and probe for Part A, with tests that do not need a GPU.
3. Request separate approval, then run Part A. No model.
4. Report. Decide on A2 (`llama-fit-params`, needs a download) only if ρ ≤ 0.2.

Not included: the adaptive algorithm, model runs, any overflow, any post to GitHub.

**Contribution path:** extend this project, then offer evidence to llama.cpp if the owner
approves. A second realistic option is AMD data for #33498.

## Status of the original hypothesis

Closed, not refuted: no support in two completed experiments under limited conditions, and no
test near the memory limit. No further experiments are planned for it. All records stay.
