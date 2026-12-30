# Phase 2B-1 Implementation

2026-12-30. Offline implementation only. **No live probe, no GPU allocation, no model.**
Working name: VRAMGuard (provisional).

## 1. Scope and status

| Task | Status |
|---|---|
| A. Environment fingerprint, manifest schema 2 | Implemented, tested with mocks |
| B. Native Vulkan probe | Implemented, compiled, tested with a fake driver. **Never run on a GPU** |
| C. Telemetry interface | Implemented; reuses the Phase 1 sampler |
| D. Memory holder | Implemented, compiled, tested in `--dry-run`. **Never allocated GPU memory** |
| E. Orchestration, dry run | Implemented on a simulator |
| F. Response metric | Implemented; registered rule kept, amendment proposed (section 5) |
| G. Reports | JSON and Markdown; synthetic output is labelled |

## 2. Structure

```
vramguard.py  command line, manifest, report
  experiment.py      sequence and safety checks; knows only a "machine" interface
    simulate.py      simulated machine (SYNTHETIC)
    live.py          real machine, imported only after authorization
      phase_1/harness.py      Monitor = watchdog, sampler, kill-on-close job (reused)
      phase_1/fingerprint.py  environment fingerprint (also used by the harness)
      build/vg_probe.exe      reads Vulkan and DXGI values
      build/vg_hold.exe       holds a bounded amount of memory
  telemetry.py       readings with source, scope, validation
  responsiveness.py  response ratio and outcome rules
```

All in `experiments/phase_2b/` unless a path is given. Python uses the standard library only.

Changes to Phase 1 code: the sampler also reports each adapter separately and its shared
memory; the manifest gets `schema_version` 2 and `environment`. Existing fields and their
meaning are unchanged. Old manifests are read as version 1 and never rewritten.

## 3. Technical choices

| Choice | Reason | Alternative |
|---|---|---|
| Native helpers in C++17 | `vulkan-1.dll` and COM interfaces are C/C++ APIs; MSVC Build Tools were already installed; separate processes are needed anyway | `ctypes`: every structure without compile-time checks |
| `native/vk_min.h`, a small Vulkan declaration file | No Vulkan SDK is installed and installing needs approval. Written from the Khronos registry; sizes are checked at compile time | Official headers. Preferable if an SDK is approved |
| Holder uses **D3D12**, not Vulkan | Official headers are in the installed Windows SDK; the adapter is chosen by LUID; one call allocates a heap that is resident by default; no shader | Vulkan: more hand-written declarations |
| Fresh and persistent probe | A new process may get a different budget than one that is already running | One probe would mix both effects |
| Decision logic apart from GPU calls | The same code runs with fakes | Mocking whole programs |

## 4. Safety layers

| Layer | Acts on |
|---|---|
| Configuration check | Limits outside the project hard limits are refused |
| Orchestrator, before every step | Missing or old telemetry, total above 6 GiB including the step, RAM below 2 GiB |
| Holder itself | Same total rule; step ≤ 256 MiB; ≤ 4 GiB held; own OS budget; ends after 15 s without a command and at its lifetime |
| Phase 1 Monitor | Stops the holder above 6.5 GiB, on low RAM, on more than 0.25 GiB shared memory, on 6 s without telemetry, at the deadline |
| Kill-on-close job | Helpers end if the program dies |

A refusal releases everything and ends the run. There is no retry. Compiled limits can only
be made stricter. The phrase for `run` is checked in Python; the native `--live` flag only
prevents accidental starts and is not an authorization.

**Residual risk:** another program can allocate at any moment. The watchdog reacts within
about one counter period (1.4 s), not instantly.

## 5. Decision metric

```
responsiveness = (F0 − F) / (E − E0)
```

E: measured adapter dedicated use. F: reported value. 0: baseline of the same cycle. All in
bytes. 1 = the fall equals the rise; 0 = no reaction; negative = F rose. It is a ratio of
changes, neither a correlation nor a fitted slope.

It is **the same ratio as in the Phase 2A plan**. The plan is unchanged, and its rule is
applied literally as "registered rule". It leaves these cases open:

| Gap in the plan | Proposed amendment ("guarded rule") |
|---|---|
| Repetitions that disagree have no outcome | Inconclusive |
| A negative ratio counts as ≤ 0.2 | Anomalous, if beyond noise |
| No minimum denominator | Rise ≥ 256 MiB and ≥ 4 × noise |
| Noise near a threshold | The uncertainty range must lie on one side |
| "Gap confirmed" sounds like a defect | "Not responsive in the tested range" |
| Thresholds inside the range stay hidden | Step-by-step ratios; "nonlinear" warning |
| Delay and release | Reported separately; unsettled levels are invalid |

Both results appear in each report. The uncertainty is a simple worst-case range from the
observed spread, not a confidence interval. **The owner decides before Phase 2B-2 which rule
is primary.** Recommendation: the guarded rule.

## 6. Known limitations

- Hand-written Vulkan declarations: sizes are checked, real behaviour is not.
- `engine_formula_free_bytes` applies the llama.cpp formula to probe values. It is **not**
  read from llama.cpp.
- The probe creates no logical device. A process with one may see another budget.
- Memory of the probe processes is not measured separately.
- Windows may move unused holder memory out of VRAM. The counter would show less than
  requested, and the step becomes invalid.
- A counter sample can be about one second older than its time stamp.
- The Phase 1 manifest calls the probe only if it has been built; otherwise the Vulkan
  fields say "unavailable".

## 7. Use

```
powershell -ExecutionPolicy Bypass -File experiments/phase_2b/build.ps1
cd experiments/phase_2b
python -m unittest
python vramguard.py dry-run fixtures/threshold.json
```
