# Decision Log

States: ACCEPTED (from the directive or approved), PROPOSED (needs the owner).

## D-001 Validate the problem before building a tuner
- **State:** ACCEPTED, 2026-12-29
- **Alternative:** implement the search method first.
- **Rationale:** staged and context-aware tuners already exist. A new method is
  useful only if ranking reversals are real and costly.
- **Risk:** a negative result means a pivot. That is acceptable.

## D-002 Native Windows Vulkan as the first backend
- **State:** ACCEPTED, 2026-12-29 (directive preference, checked)
- **Evidence:** the native Vulkan driver exposes the GPU with cooperative matrix
  support. WSL has no `/dev/kfd`. ollama#14439 reports HIP failure on the same GPU
  model on Windows, with Vulkan as the workaround.
- **Alternatives:** HIP on Windows (later); WSL (rejected for GPU measurements).
- **Risk:** inference has not been tested yet.

## D-003 Run and develop the tooling in native Windows Python
- **State:** PROPOSED. Differs from the original preference for WSL.
- **Rationale:** the runner must own Windows processes and read Windows memory
  counters. WSL can also hold up to 7.7 GiB RAM during benchmarks.
- **Alternative:** edit in WSL, run on Windows. More moving parts, no clear gain.

## D-004 Start with `qwen3:4b`, not `qwen3:8b`
- **State:** PROPOSED
- **Rationale:** calculated 3.45 GiB at 8K leaves a wide margin.
- **Trade-off:** cannot test VRAM pressure, so a negative result is limited.

## D-005 Use an official prebuilt llama.cpp binary
- **State:** SUPERSEDED by D-009; nothing was downloaded
- **Alternatives:** compiling (heavy, no cmake); Ollama's bundled `llama-server`
  (no `llama-bench`, build tied to Ollama).

## D-006 Separate Type F from Type P reversals
- **State:** ACCEPTED, 2026-12-29
- **Rationale:** memory formulas already predict most feasibility changes.
  Counting them as discoveries would exaggerate the contribution.

## D-007 Pin and record the engine build
- **State:** ACCEPTED, 2026-12-29
- **Evidence:** #30039 and #30688 show large performance changes between builds,
  and new builds appear several times a day.

## D-008 Add PASHA as a baseline
- **State:** PROPOSED
- **Rationale:** it already adapts maximum resources and is close to our idea.
  Leaving it out would make a comparison unfair.

## Unresolved risks

| Risk | Effect | Plan |
|---|---|---|
| Reversals may not exist here | No basis for a new algorithm | Decision table in the hypothesis document |
| LLMSYS-HPOBench and Norn overlap | Weak novelty | Read both in full before Phase 5 |
| No GPU temperature or clock data | Heat may look like a depth effect | Reverse order, drift check |
| Capacity and depth are mixed in `llama-bench` | Wrong cause assigned | Stage D with fixed capacity |
| Implicit Steam Vulkan layers | Crash or extra noise | Disable for our process only |
| One machine | Limited generality | State it in every report |

# Phase 1 decisions (2026-12-29)

## D-009 Use the `llama-server` bundled with Ollama
- **State:** ACCEPTED through the pilot authorization, 2026-12-29
- **Evidence:** it runs standalone, reports upstream commit `868803eb5`, and lists
  the GPU through Vulkan when `GGML_BACKEND_PATH` points to its Vulkan library.
- **Advantages:** no download; fixed `--ctx-size` separates capacity from depth.
- **Alternatives:** official release (~31 MB, includes `llama-bench`).
- **Risks:** possible Ollama patches; an Ollama update replaces the files. The
  harness checks hashes and stops if they changed.

## D-010 Three profiles, three depths, two blocks
- **State:** ACCEPTED through the pilot authorization, 2026-12-29
- **Rationale:** the Phase 1 directive asks for about 18 observations. The earlier
  six configurations are reduced to engine defaults, flash attention off, and
  partial offload.
- **Cost:** microbatch size and KV cache in system RAM are not tested.

## D-011 Practical margin raised from 5% to 10%
- **State:** ACCEPTED before measurement, as the hypothesis document allows
- **Rationale:** two repetitions cannot resolve small effects.

## D-012 Minimal harness instead of a framework
- **State:** ACCEPTED
- **Rationale:** standard library only; one harness file and one analysis file. It
  is a pilot tool and may be discarded in Phase 2.

## D-013 Close two watchdog gaps before the run
- **State:** ACCEPTED, 2026-12-29, before any model was loaded
- **Rationale:** time and telemetry limits were not enforced during a request.
  Matrix, thresholds and decision rules did not change.

## D-014 Recommendation after the pilot
- **State:** PROPOSED; the owner decides
- **Recommendation:** NO-GO for the current hypothesis under the tested conditions.
- **Evidence:** ranking A > B > C at every depth, no cliff, zero regret.
- **Next:** one memory-tight test with `qwen3:8b`, as the Phase 0 decision table
  says, then pivot if it is also negative.
- **Risk:** memory pressure is untested; stopping now could miss an effect there.

## D-015 Phase 1B: one memory-demanding test
- **State:** ACCEPTED by the owner's Phase 1B directive, 2026-12-29; benchmark not
  authorized yet
- **Decision:** `qwen3:8b`, engine defaults plus three microbatch sizes, three depths,
  three blocks. Thresholds unchanged; all three blocks must agree.
- **Details:** [PHASE_1B_METHODOLOGY.md](../experiments/PHASE_1B_METHODOLOGY.md)

## D-016 GPU memory limit for Phase 1B
- **State:** OPEN; the owner decides
- **Problem:** capacity 8448 with full GPU placement needs about 6.9 GiB in total,
  above the 6.5 GiB limit of 1A.
- **Options:** keep 6.5 GiB with capacity 4352, or raise the limit to 7.2 GiB.
- **Recommendation:** 7.2 GiB, because the smaller option probably cannot answer the
  memory question.
- **Risk:** about 0.9 GiB from the physical limit; other programs can use that space.

## D-017 Read GPU sensors through the installed AMD library
- **State:** ACCEPTED, 2026-12-29
- **Rationale:** temperature, clocks and power were missing in 1A. The library comes
  with the driver, and only a read function is called.

## D-018 Phase 1B run stopped; no automatic retry
- **State:** ACCEPTED; follows the pre-registered rule
- **Outcome of D-016:** the owner authorized option 1 (6.5 GiB).
- **Evidence:** 6.51 GiB in total. Our process used 5.29 GiB, as estimated; memory
  outside it rose from 0.98 to 1.22 GiB.
- **Lesson:** the start gate left 0.04 GiB of margin in the worst allowed case.
- **Research decision:** INCONCLUSIVE.
- **Open, the owner decides:** option 2 with other GPU programs closed and a start gate
  of at most 1.0 GiB (recommended), repeat option 1, or pivot.

## D-019 Keep the 6.5 GiB limit and add an admission rule
- **State:** ACCEPTED; the limit follows the owner's recovery directive, 2026-12-29
- **Rule:** projected process + highest idle use over 60 s + 0.35 GiB ≤ 6.5 GiB. A
  refusal loads nothing.
- **Evidence:** idle use alone varied by 0.17 GiB; the external rise in 1B was 0.245 GiB.
- **Closes D-018's open point:** the 7.2 GiB option was declined by the owner.

## D-020 Recovery experiment at capacity 2304
- **State:** ACCEPTED; authorized by the owner and executed on 2026-12-30 (see D-023)
- **Rationale:** capacity 4352 fails the rule at every idle level observed so far.
- **Cost:** it cannot answer the original memory-boundary question.
- **Rule:** one attempt; then a strategic review.
- **Details:** [methodology](../experiments/PHASE_1B_RECOVERY_METHODOLOGY.md)

## D-021 Project paused
- **State:** ENDED on 2026-12-30, when the owner resumed; accepted 2026-12-29
- **Effect at the time:** the recovery benchmark (D-020) is not authorized and was not started.
- **Resume:** [SESSION_HANDOFF.md](../../SESSION_HANDOFF.md)

## D-022 Run the recovery experiment with the changed GPU driver
- **State:** ACCEPTED by the owner, 2026-12-30, after the change was reported
- **Evidence:** driver 32.0.32031.5009 (Radeon Software 26.12.1), before 32.0.31044.16.
  Engine, Vulkan library and model hashes are unchanged.
- **Rationale:** all three profiles use the same driver, so the internal comparison holds.
- **Cost:** speeds cannot be compared with 1A.
- **Gap:** the harness does not record the driver version. Fix before any further run.

## D-023 Outcome of the recovery experiment
- **State:** the outcome is final; the direction is OPEN and the owner decides
- **Evidence:** 27/27 valid, no candidate reversal, no cliff, zero regret. Largest
  difference: 7.5%, in prefill.
- **Limit:** the memory-boundary question stays unanswered (5.77 of 7.95 GiB).
- **Recommendation:** direction B, starting with a prior-art review and no benchmark.
- **Details:** [findings](../research/PHASE_1B_RECOVERY_FINDINGS.md)

# Phase 2A decisions (2026-12-30)

## D-024 Close the ranking reversal hypothesis
- **State:** ACCEPTED through the owner's Phase 2A directive
- **Evidence:** 45 valid measurements in two completed experiments; no reversal, no cliff.
- **Limit:** closed, not refuted. Behaviour near the memory limit was never measured.
- **Effect:** no further experiments for it; all records are kept.

## D-025 Do not build the adaptive risk-aware memory optimizer now
- **State:** ACCEPTED by the owner on 2026-12-30 (first PROPOSED). Replaces direction B, recommended in D-023
- **Evidence:** exact buffer prediction, margin-based admission and calibrated margins all
  exist. Possible gain in our data: at most 169 MiB. A margin learned from 1A would have
  admitted the 1B run that crossed the limit.
- **Details:** [decision](../experiments/PHASE_2A_DECISION.md)

## D-026 Pivot to the reliability of reported free VRAM
- **State:** ACCEPTED by the owner on 2026-12-30 (first PROPOSED). Phase 2B-1 approved;
  Phase 2B-2 needs separate approval
- **Evidence:** the engine reported 7275 MiB free while external use ranged from 697 to about
  1150 MiB. Similar CUDA report: llama.cpp #35752.
- **Risk:** the budget may react at higher use; then the direction ends.
- **First step:** a probe without a model, stop rule in the
  [plan](../experiments/PHASE_2A_EVALUATION_PLAN.md).

## D-027 Correction: driver overhead is not one constant
- **State:** ACCEPTED; measured
- **Evidence:** 53–150 MiB with full offload (16 processes), 335 and 539 MiB with partial
  offload. The 96 MiB used in earlier estimates applies only to full offload.

## D-028 Record the driver in every manifest
- **State:** IMPLEMENTED in Phase 2B-1 (first PROPOSED); not yet used in a real run
- **Evidence:** none of the three raw manifests contains it.

# Phase 2B-1 decisions (2026-12-30)

## D-029 Native helpers without a Vulkan SDK
- **State:** ACCEPTED within the Phase 2B-1 scope
- **Decision:** C++17 with the installed MSVC Build Tools; a minimal Vulkan declaration file
  written from the Khronos registry, with compile-time size checks.
- **Alternative:** install the SDK; needs approval and was not necessary.
- **Risk:** not verified on hardware. The hardware plan starts with a single reading.

## D-030 The memory holder uses D3D12 heaps
- **State:** ACCEPTED within the Phase 2B-1 scope
- **Rationale:** official headers are installed, selection by LUID, no shader needed.
- **Limit:** an allocation does not prove residency; only the adapter counter counts.

## D-031 Reuse the Phase 1 Monitor as watchdog
- **State:** ACCEPTED within the Phase 2B-1 scope
- **Effect:** hard limits stay at 6.5 GiB total VRAM and 2 GiB free RAM. Planned ceiling for
  the experiment: 6.0 GiB.

## D-032 Outcome rule for the budget experiment
- **State:** ACCEPTED by the owner on 2026-12-30, before any hardware measurement (first
  OPEN): guarded rule primary, registered rule also reported
- **Evidence:** the Phase 2A rule has no outcome for disagreeing repetitions, treats negative
  ratios as "not responsive", and sets no minimum denominator.
- **Proposal:** use the guarded rule as primary and also report the registered rule. The
  Phase 2A plan was not changed.
- **Details:** [implementation](../experiments/PHASE_2B_IMPLEMENTATION.md), section 5

# Phase 2B-2 decisions (2026-12-30)

## D-033 Method frozen before the hardware experiment
- **State:** ACCEPTED; written before the first live probe
- **Rule:** the guarded criteria of D-032 with unchanged thresholds. The owner's category
  NONLINEAR is made explicit, in this order: incomplete → INCONCLUSIVE; beyond-noise
  negative or above 1.2 → ANOMALOUS; step ratios that differ by more than 0.6 in every cycle
  → NONLINEAR, in only some cycles → INCONCLUSIVE; then RESPONSIVE, NOT RESPONSIVE IN THE
  TESTED RANGE, PARTIAL, otherwise INCONCLUSIVE.
- **Pilot criteria:** counter rise at least 80% of 256 MiB and more than 3 times the baseline
  spread; holder shared memory rise at most 64 MiB; return to within 64 MiB (or twice the
  baseline spread, if larger) of the baseline.
- **Admission:** at least 10 counter samples; spread at most 64 MiB; at least 3 GiB free RAM;
  room for the planned step below 6.0 GiB; no loaded model, llama-server or helper process.
- **Budget:** one attempt, 25 minutes for all stages together.

## D-034 Hardware experiment blocked by Smart App Control
- **State:** CLOSED on 2026-12-30 (first OPEN): the owner defers the experiment. No bypass, no
  rewrite to avoid the check, no signing. The native code stays as an optional, unverified part
- **Evidence:** Windows refused to start the rebuilt, unsigned self-test (Code Integrity
  event 3077). Without it the safety review is incomplete, so no stage was started.
- **Not done:** no setting changed, no rebuild to get another verdict, no other host program.
- **Options:** (a) the owner has the helpers signed with a trusted certificate; (b) move the
  probe and holder to Python `ctypes` as a reviewed design change, only if the owner accepts
  that code runs this way on a machine with Smart App Control; (c) end the hardware part and
  publish the offline tool and this result. Turning Smart App Control off is the owner's own
  decision about the whole machine and is not recommended for this experiment.
- **Details:** [results](../experiments/PHASE_2B_HARDWARE_RESULTS.md)

# MVP decisions (2026-12-30)

## D-035 Return to the original goal: a usable AutoTuner
- **State:** ACCEPTED by the owner
- **Effect:** research no longer blocks the product. Existing results are reused as data.

## D-036 New package `autotuner/`, existing harness reused
- **State:** ACCEPTED within the MVP scope
- **Rationale:** the harness already has the safety mechanisms. Moving it would break the
  history of the experiments, so it is imported from the checkout.
- **Cost:** live runs and Windows detection need the repository, not only the package.

## D-037 The harness no longer starts `vg_probe` by itself
- **State:** ACCEPTED; corrects a Phase 2B-1 choice
- **Rationale:** the helper is unverified and may be blocked. It is now opt-in
  (`native_probe`), and the native tests are skipped with the reason BLOCKED.

## D-038 Selection method
- **State:** ACCEPTED within the MVP scope; established techniques, no novelty claim
- **Decision:** evidence check, constraints, Pareto filter over decode, prefill and memory,
  then one documented rule per goal. Margins: 10% speed (fixed before Phase 1A), 5% memory
  (chosen now, after seeing the data).
- **Alternative:** one weighted score for everything; hides trade-offs.

## D-039 Memory prediction from the GGUF header
- **State:** ACCEPTED within the MVP scope
- **Evidence:** weights and KV cache match 18 recorded processes within 0.02 MiB. The compute
  buffer formula was fitted to the same two qwen3 models, so this is not independent
  validation. Other architectures: NEEDS_MEASUREMENT.

## D-040 Open before publication
- **State:** PARTLY CLOSED by D-044 and D-045; the first local commit is approved
- **Items:** software license; names of background programs in the recovery data; first commit.

# Final validation (2026-12-30)

## D-041 Evaluation frozen before the hardware validation
- **State:** ACCEPTED; written before any new measurement
- **Workload:** `qwen3:8b` Q4_K_M, context 2304, prompt 1024 random token ids, 128 generated
  tokens, temperature 0, seed 1, one warm-up (1024 + 16) per process, new process per
  measurement. The prompt is the same in every round.
- **Configurations:** `c1bc2ae1` experimental baseline; `cb1c8560` microbatch 512; `c8bd785f`
  microbatch 256; `c7ea0c20` microbatch 128.
- **Baseline, precisely:** the engine chooses GPU layers, batch, microbatch, threads and flash
  attention. Context, one slot, disabled prompt cache and disabled speculation are fixed by
  us, equally for all. It is therefore not the untouched engine default.
- **Recommendation to test:** `c8bd785f`, chosen by the tool for goal `balanced` from the
  Phase 1B Recovery data at this prompt length.
- **Identical settings:** if the engine reports the same layers, context, batch, microbatch,
  flash attention, threads and buffers for two configurations, only the first is repeated.
  The one extra measurement is kept as a same-settings comparison.
- **Outcome against the baseline:** latency clearly lower (every repetition, mean at least
  10%) or memory clearly lower (at least 5%) without the other becoming clearly worse:
  meaningful improvement. Clearly better in one and clearly worse in the other: trade-off.
  Clearly worse only: regression. None: practical equivalence. Fewer than two valid
  repetitions: insufficient evidence.
- **Margins:** 10% was fixed before Phase 1A. 5% was chosen after the historical data, so it is
  exploratory there; for this new session it is fixed in advance.
- **Limits:** 6.5 GiB VRAM, 2 GiB free RAM, 7.5 GiB free RAM at the start, 30 minutes,
  12 measurements, one attempt.

## D-042 Fixes from the audit before the session
- **State:** ACCEPTED
- **Changes:** hashing and cleanup time now count against the 30 minutes; at most 12
  measurements are enforced in code; rounds are not combined if driver or files change;
  configurations with identical effective settings are measured only once.

## D-043 Result of the hardware validation
- **State:** RECORDED; the only authorized session is used
- **Evidence:** 10 of 10 measurements valid, 8 min 10 s, no safety event. Outcome under D-041:
  **practical equivalence**. Recommended against baseline: latency 0%, memory −1.7%.
- **Finding:** the engine chose exactly the settings of `cb1c8560` by itself.
- **After the session:** two display fixes (replay label, hint that the default is equally
  good). Selection rules and data are unchanged.

## D-044 Publication copies instead of changed originals
- **State:** ACCEPTED
- **Decision:** `experiments/sanitize.py` replaces names of background programs, the home
  directory and the host name. The originals stay local and are ignored by Git.
- **Check:** all 56 recovery rows are equal apart from the names.

## D-045 License
- **State:** ACCEPTED by the owner: MIT, Copyright (c) 2026 Bahattin Böber
- **Review:** no copied third-party source and no runtime dependency. `vk_min.h` follows names
  and values of the Khronos registry; the source is named in the file and in the README.

## D-046 Windows launcher blocked by Smart App Control
- **State:** ACCEPTED as a limitation
- **Evidence:** the unsigned `autotuner.exe` made by the installer was blocked at its first
  start (Code Integrity event 3077). The test script did not stop there and started the same
  file again seconds later; Windows then allowed it. No setting was changed.
- **Decision:** `python -m autotuner` is the documented way on Windows.

## D-047 Report files
- **State:** ACCEPTED
- **Decision:** the MVP learning, implementation and test reports were renamed to `FINAL_*` and
  extended, to avoid two versions of the same report.

## D-048 Publication
- **State:** ACCEPTED by the owner on 2026-12-30
- **Evidence:** public repository created, all 126 files identical to the local commit, first CI
  run passed without changes to code or tests.
- **Condition for the tag:** CI must also pass for the commit that is tagged.
