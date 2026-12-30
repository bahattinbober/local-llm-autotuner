# Final Test Report

2026-12-30. The automated tests are offline. Hardware behaviour was checked in
[one live session](FINAL_BENCHMARK_RESULTS.md) only.

| Suite | Windows | Linux (WSL) |
|---|---|---|
| `tests/` AutoTuner | 58 passed | 58 passed |
| `experiments/phase_1` harness | 30 passed | Windows only |
| `experiments/phase_1` fingerprint | 13 passed | Windows only |
| `experiments/phase_2b` without native programs | 30 passed | not run |
| `experiments/phase_2b` with native programs | **8 BLOCKED**, reported as skipped (D-034) | not run |
| Native self-test | **BLOCKED** | not applicable |

Failed: 0. The suites also passed in a clean copy that contained only the files meant for
publication.

## Package

| Check | Result |
|---|---|
| Wheel built offline with cached `setuptools` | Passed; 10 modules, no dependencies |
| Installed in an isolated environment | Passed on Windows and Linux |
| `autotuner` command | Linux: passed. Windows: **blocked by Smart App Control at the first start**, allowed seconds later; not reliable (D-046) |
| Installed package through `python -m autotuner` | Windows: version, inspect, plan, explain, export |
| All commands from the installed package | Linux: passed; `optimize --live` refuses without the phrase |
| Without the repository | Recorded data, detection and live runs end with a clear message |

## GitHub Actions

[First run](https://github.com/bahattinbober/local-llm-autotuner/actions/runs/52720594555), commit `59e6029`: all 4 jobs passed.

| Job | Result |
|---|---|
| AutoTuner, Ubuntu and Windows | 58 passed each; `pip install .` and the `autotuner` command worked |
| Phase 1 harness and fingerprint, Windows | 43 passed |
| Phase 2B, Windows | 30 passed, **8 skipped as BLOCKED** |

These are offline tests. CI has no suitable GPU and proves nothing about speed or GPU memory.
GitHub warns that the two actions target the outdated Node.js 20; they still run.

## What the AutoTuner tests cover

| Area | Examples |
|---|---|
| Model files | Tied weights, damaged and truncated files, names that try to leave the folder |
| Hardware | Missing values, no or several GPUs, support levels, invalid files |
| Candidates | Bounded, unique, valid; invalid combinations with reasons; context never reduced |
| Memory | Parts against 28 engine logs; the run stopped in Phase 1B would be rejected; missing values are never feasible |
| Historical data | 18, 0, 27 and 10 valid rows; different runs are not comparable; disturbed rows excluded |
| Optimizer | Dominance, goals, ties, overlapping ranges, constraints, insufficient evidence; 300 random SYNTHETIC cases always leave a choice |
| Benchmark bridge | Fake harness: no start without the phrase, limits, stop without retry, time budget, identical settings, changed driver |
| Publication | No program or user names in published data; cleaning keeps every number |
| Commands | Every command, exit codes, labels, exported settings read back to the same ID |

## Can the tests fail?

Sixteen faults were inserted one at a time into temporary copies, for example a removed memory
margin or authorization check, and seven more after
the audit. All 23 were detected.

## Offline evaluation on recorded data

| Dataset | speed | balanced | low-memory | Search cost, balanced |
|---|---|---|---|---|
| 1A, prompt 4096 | A, engine default | A | C | 5 of 6 measurements |
| Recovery, prompt 512 | U256, tie | U128, tie | U128, tie | 9 of 9 |
| Validation, prompt 1024 | microbatch 256, tie | microbatch 256, tie | microbatch 128, tie | 10 of 12 |

At every recorded depth and for every goal, the bounded search chose the same configuration as
all data together. The datasets are small, so this shows that the code works, not that the
search is efficient. **No speedup over the engine default was found.**

## Not tested

- Live runs with other models, partial offload or larger contexts. A real safety stop inside
  `optimize --live`; Phase 1B showed one in the same harness.
- Hardware other than the development machine; detection on other systems.
- Prediction for models that were not used to build it.
