# Phase 2A Telemetry Analysis

2026-12-30. Based on recorded Phase 1 data plus one read-only `vulkaninfo` query and
Windows counter readings. No model was loaded.

## 1. Nine quantities that are easy to confuse

| Quantity | Meaning | Source here | Reliable for us? |
|---|---|---|---|
| Physical capacity | Memory on the card | Heap size: 8144 MiB | Yes |
| Budget | What the OS suggests *this process* may keep resident | Vulkan `heapBudget`: 7275 MiB | As a hint. Not "what is free" |
| Global dedicated use | VRAM in use by all programs | `GPU Adapter Memory` counter | Best available. Sampled every ~1.4 s |
| Process dedicated use | VRAM charged to one process | `GPU Process Memory` counter | Good for our process: buffers plus a plausible overhead. Not additive over processes |
| Vulkan heap usage | Estimate for the calling process | `heapUsage` | Only from inside that process |
| Engine buffers | What the engine requested | Engine log | Exact for requests, silent about residency |
| Driver-managed memory | Pipelines, command buffers, page tables, alignment | Not reported; process − buffers | Only as a remainder |
| Shared GPU memory | System RAM used by the GPU | Process counter, shared | Yes; the main sign of a spill |
| Reported vs. actual | A counter is a view, not the hardware | – | Compare at least two sources |

**Can our harness separate them?** Capacity, global, own dedicated, own shared and engine
buffers: yes. Driver memory: only as a remainder. Budget: only as text in the engine log.
Which *other* program uses memory: no.

"External" is adapter total minus our process. Driver memory that is caused by us but not
charged to us would appear there. We cannot exclude this for the 1B rise.

## 2. Phase 1 statements, checked against raw data

| Statement | Result |
|---|---|
| 1A: 18/18 valid, no reversal, no cliff | Confirmed |
| 1B: stopped by our watchdog, 0 measurements, no physical out-of-memory | Confirmed: 6.51 of 7.95 GiB, shared memory 45 MiB |
| Recovery: 27/27 valid, no reversal, no cliff | Confirmed |
| "Overhead is about 96 MiB" | **Only for full offload**, where it was 53–150 MiB (16 processes). Partial offload (1A, profile C): 335 and 539 MiB |
| "External memory varied by 0.025 GiB" in the recovery | A step *between* processes. Within each process the rise was 0 |

## 3. Main finding: the budget did not follow external use

The engine computes free memory as `min(heapBudget, heap size) − heapUsage`
(`ggml_backend_vk_get_device_memory` in `ggml-vulkan.cpp`).

| Situation | External use (counter, MiB) | Free memory reported (MiB) |
|---|---|---|
| 1A, 7 starts, old driver | 929–981 | 7272 in all |
| 1B, 1 start, old driver | 1036 | 7272 |
| Recovery, 10 starts, new driver | 697–722 | 7275 in all |
| `vulkaninfo` now, Chrome open, new driver | 1135–1160 | 7275 |

- **Observation:** with the new driver, external use differed by about 450 MiB and the
  reported value did not change by 1 MiB. Between the drivers it changed by 3 MiB.
- **Interpretation:** in this range it is a constant (capacity − 869 MiB), not a
  measurement of free memory.
- **Not shown:** behaviour above ~1.2 GiB external use. Microsoft documents that budgets
  are mainly imposed under memory pressure, so it may start to react there.
- **Not shown:** any harm. We observed no spill and no slowdown.

**When could it matter?** Calculated, not measured. `--fit` keeps 1024 MiB of the reported
7270 MiB, so its buffers may reach 6246 MiB. With ~100 MiB overhead, physical capacity is
exceeded when external use is above about 8144 − 6346 ≈ **1800 MiB**. A browser and desktop
stayed below this in all our readings; a game or a second model may not. The default margin
therefore protects ordinary use, by its size and not by measuring.

Because Ollama, the llama.cpp router and Auto-Tuner use the same value, the effect would
reach them too. This follows from their source code and was not tested.

## 4. Driver change

Driver 32.0.31044.16 (1A, 1B) → 32.0.32031.5009 (recovery).

- **Harness limitation confirmed:** no driver field exists in any of the three raw
  manifests. The version is known only from documents and, for the recovery, from a field
  added by hand to the shareable copy.
- File hashes cannot detect a driver change.
- A driver can change alignment, pipeline memory, budget and eviction. Observations from
  different drivers must not be pooled without a check.
- The 1B rise did not recur with the new driver, but the machine was also quieter. The
  causes cannot be separated.

**Planned correction (not implemented):** record driver version, Radeon Software version,
Vulkan driver and API version, heap size, budget and usage at every process start; store a
fingerprint of driver + engine + Vulkan library; refuse to reuse calibration when it
differs.

## 5. Other limits

- Peaks between samples can be missed. Each request has only 1–3 samples.
- Counters show assignment, not access speed. #33498 reports buffers that Vulkan and DXGI
  call VRAM but that are in system memory.
- `Get-Counter` returned a constant value for 58 s on a quiet machine. A test window showed
  that the counter was alive (593 → 634 → 597 MiB).
