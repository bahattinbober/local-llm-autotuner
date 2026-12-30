# Phase 2B-2 Hardware Test Plan

# NOT EXECUTED — OWNER AUTHORIZATION REQUIRED

## 1. Question

When another process holds more VRAM, do the Vulkan and DXGI budgets fall, and by how much?
The experiment **cannot** show a slowdown, a llama.cpp defect, or behaviour on other systems.

## 2. Stages

| Stage | Action | Continue only if |
|---|---|---|
| 1. Probe only | `vg_probe.exe --live --once --select 1002:7590` | Heap size is 8,539,602,944 bytes, the LUID exists in the counters, the budget is plausible (7275 MiB on 2026-12-30) |
| 2. Smallest hold | One cycle with a single 256 MiB step, in its own configuration file | The counter rises by at least 80% of it and returns to the baseline |
| 3. Full run | Section 3 | – |

Stage 1 is the first real test of the hand-written Vulkan declarations. A crash or an
implausible value ends the session.

## 3. Full run

| Item | Value |
|---|---|
| Steps | 0, 512, 1024, 2048, 3072, 4096 MiB, up and down; increments of 256 MiB |
| Repetitions | 3 cycles, each with a new holder and a new persistent probe |
| Readings | 6 per level; the last 3 also start a fresh probe |
| Primary series | Vulkan budget, persistent probe |
| Secondary | Fresh probe, engine formula, DXGI budget |
| Primary rule | Owner's choice: registered or guarded |

```
cd experiments/phase_2b
python vramguard.py run --authorize "PHASE 2B-2 HARDWARE TEST ON"
```

## 4. Resources

| Resource | Expected |
|---|---|
| VRAM | Up to 4 GiB held; total planned ≤ 6.0 GiB; hard stop at 6.5 GiB |
| RAM | Below 0.5 GiB for the tools (estimate); stop below 2 GiB free |
| GPU load | None planned: no shaders. Creating heaps causes short memory activity |
| Duration | About 12–15 minutes (calculated from the sampling settings); limit 25 minutes |
| Downloads, models | None |

Close games, video and other GPU programs. An open browser is allowed but should be left
alone, because its changes add noise. With more than about 2 GiB in use before the start, the
4 GiB step is skipped.

## 5. Stop conditions

Total above 6.5 GiB; free RAM below 2 GiB; more than 0.25 GiB of shared memory for the
holder; missing telemetry; any helper error; time limit. **One attempt.** A stopped run is
reported as it is, and repeating it needs new approval.

## 6. After the run

| Outcome | Next step |
|---|---|
| Responsive | Report the negative result; the direction ends |
| Partial or nonlinear | Describe where the reaction starts; owner decides |
| Not responsive in the tested range | Propose stage A2 of the Phase 2A plan; needs a new approval |
| Inconclusive or anomalous | Report; no automatic repetition |

In every case: raw data stays local, and the driver version is recorded.
