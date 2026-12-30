# Phase 2B-1 Test Report

2026-12-30. **Passing tests do not prove correct behaviour on hardware.** No test used a GPU.

## 1. Results

| Suite | Result | Uses |
|---|---|---|
| `phase_2b/build/selftest.exe` | 45/45 checks | Fake Vulkan driver, fake allocator |
| `phase_2b/test_vramguard.py` | 35/35 | Simulator; real helper process in `--dry-run` |
| `phase_1/test_fingerprint.py` | 13/13 | Mocked devices, registry and counters |
| `phase_1/test_harness.py` (existing, unchanged) | 30/30 | Fake server |

The helpers compile without warnings at `/W4 /WX`.

## 2. Coverage of the requested cases

| Area | Cases |
|---|---|
| Manifest | New fields, missing driver, missing Vulkan data, old manifests, unknown versions, two GPUs, answer from another GPU |
| Telemetry | Valid, missing, zero, negative, units, several adapters, several heaps, time gaps, missing extension |
| Safety | Step above the limit, already above the limit, low RAM, no telemetry at start and in mid-run, watchdog, time limits, cleanup after errors, no retry, no start without authorization |
| Analysis | Constant, full, partial, delayed, threshold, noisy, zero and small denominators, missing readings, release with hysteresis, disagreeing repetitions |
| End to end | Whole sequence over real pipes; five synthetic scenarios with reports |

## 3. Can the tests fail?

Twelve faults were inserted one at a time into temporary copies, for example a removed limit
or a wrong sign. Eleven were detected. The twelfth, two counter entries for one adapter, was
not at first; after a test for it was added, it was detected as well.

## 4. Faults found during development

| Fault | Fix |
|---|---|
| Snapshots with a gap of exactly 0 s were discarded, because `filter(None, …)` treats 0.0 as missing | Explicit check for `None`, with a test |
| A series sampled less often was reported as having missing data | "Not sampled" and "missing" are now different |
| Compiler warning about structure alignment in `vk_min.h` | Natural 8-byte type instead of suppressing the warning |

## 5. Not tested

- Any Vulkan, DXGI or D3D12 call on the real driver.
- Whether held memory appears in the adapter counter.
- Whether Windows returns the memory at once after a forced stop.
- Real counter delay together with the helpers, and the real run time.
- The new sampler text with real counters; only with a fake `Get-Counter`.
- Other GPUs, integrated GPUs, several GPUs.
