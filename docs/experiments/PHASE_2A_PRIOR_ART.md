# Phase 2A Prior Art

Inspected 2026-12-30. Research only; nothing below was run. Levels: **CODE** (relevant
source read, not a full audit), **DOCS**, **TEXT** (relevant passages of the paper),
**ABSTRACT**. Reported performance numbers belong to their authors.

## 1. Conclusion

1. Every building block of "risk-aware memory admission" already exists: exact
   configuration-specific prediction, admission with a margin, eviction, one-sided
   calibrated margins with a sliding window, and peak prediction for external load.
2. We found no local tool that combines a *learned* margin with *external* VRAM on
   Windows. This comes from a limited search and is not a novelty claim.
3. A smaller and better supported gap appeared: on our card, the free Vulkan memory the
   engine relies on **did not react to other programs** in the tested range
   ([telemetry analysis](PHASE_2A_TELEMETRY_ANALYSIS.md), section 3).

## 2. Local inference tools

| Project, version | Relevant capability and source | Solves the proposed problem? | Remaining gap | Level, confidence |
|---|---|---|---|---|
| [llama.cpp](https://github.com/ggml-org/llama.cpp) `868803eb5`, `--fit` | `common/fit.cpp`, `common_get_device_memory_data_impl`: builds model and context with `no_alloc = true` and reads the real buffer sizes. `common_params_fit_impl`: compares with free memory, then reduces context, then layers. Fixed margin 1024 MiB (`common/common.h`, `fit_params_target`), minimum context 4096 | Prediction: **yes**, for its own buffers. Margin: fixed. Background: only through the backend's free value, read once at load | Overhead outside its buffers; trust in the free value; changes after load | CODE, high |
| llama.cpp router, [#21231](https://github.com/ggml-org/llama.cpp/pull/21231) (2026-10-27) | `tools/server/server-models-sched.cpp`: `available()` = total − external − held; `deficit()` applies `--models-memory-margin`; unloads the least recently used model. Replaces the estimate by real usage after load | **Mostly**: this is admission control with an external term | `external` = total − reported free − own use, so it inherits the free value. Fixed margin; loads anyway if nothing else is loaded | CODE, high |
| [Ollama](https://github.com/ollama/ollama) `16d307b` | `server/sched.go`: predicted memory must be ≤ 80% of free, otherwise evict; takes the smaller of reported and self-computed free memory; `MinimumMemory` 457 MiB; `OLLAMA_GPU_OVERHEAD` | Partly: admission and eviction with fixed rules | Free memory comes from the engine (`discover/llama_server.go`, `--list-devices`, or a native ggml probe). No learning. Non-macOS memory-headroom monitoring reads only system RAM (`discover/memory_headroom.go`) | CODE, high |
| [DaWasteh/Auto-Tuner](https://github.com/DaWasteh/Auto-Tuner) `1203e1a` | `adaptive_memory.py`, `plan`/`fits`: tries up to four fallback stages (prompt cache off, no draft, no vision) for MoE models on Windows + Vulkan, ≤ 12 GB VRAM. `performance_target.py`: fixed safety of 0.15–0.30 GB | Partly: **conservative fallback on our platform exists**. Despite the name, margins are not learned | `hardware.py` reads the Windows adapter counter, but later overwrites free VRAM with the engine's `--list-devices` value when available | CODE, moderate (62,000 lines, partly read) |
| [Najafu/llama-autotune](https://github.com/Najafu/llama-autotune) `0e66e62` | `constraints.py`: `safety_margin` = max(512 MiB, 10%); `plan_memory` applies savings in order of least harm | Yes for **system RAM**, fixed rule | No GPU memory | CODE, high |
| [troehrig/llama-cpp-autotune](https://github.com/troehrig/llama-cpp-autotune) `f12ea67` | `llama_autotune.py`: reserve = max(1.5 GiB, 6%); free memory from `nvidia-smi` | No | No AMD memory reading, fixed reserve | CODE, high |
| [text-generation-webui VRAM formula](https://oobabooga.github.io/blog/posts/gguf-vram-formula) | Fitted on 19,517 measurements; a 577 MB buffer gave 95% successful loads | **Empirical margin with a stated success rate: yes** | NVIDIA; one global buffer; no background change | TEXT, high |
| [llmfit](https://github.com/AlexsJones/llmfit), [VRAMScout](https://pypi.org/project/vramscout/) | Estimators for model choice | Not established | Not inspected in code | DOCS / search result only, low |

## 3. Platform interfaces

| Source | What it says | Consequence |
|---|---|---|
| [VK_EXT_memory_budget](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceMemoryBudgetPropertiesEXT.html) | `heapUsage` estimates the **current process** only. Values are not invariant and may change with other system activity | It does not promise that other programs are subtracted |
| [WDDM residency budgets](https://learn.microsoft.com/en-us/windows-hardware/drivers/display/process-residency-budgets) | The budget "generally will only be imposed when the system is under memory pressure" | A constant budget on a quiet system is documented behaviour, not necessarily a bug |
| [DXGI_QUERY_VIDEO_MEMORY_INFO](https://learn.microsoft.com/en-us/windows/win32/api/dxgi1_4/ns-dxgi1_4-dxgi_query_video_memory_info) | Budget and usage of the application; above the budget, stuttering or slowdowns are possible | Also a per-process view |
| [Task Manager GPU data](https://devblogs.microsoft.com/directx/gpus-in-the-task-manager/) | Data comes from the video memory manager. Per-process values can add up to more than the total, because shared memory is counted several times | Explains why our process sum (3.12 GiB) exceeded the adapter value (1.05) |
| [Vulkan Memory Allocator](https://gpuopen-librariesandsdks.github.io/VulkanMemoryAllocator/html/staying_within_budget.html) (AMD) | Over-commitment may work, slow down or fail, depending on GPU, driver and OS | Exceeding VRAM is not the same as an error |

## 4. Scientific methods

| Work | Relevance | Already covers us? | Level |
|---|---|---|---|
| [MAPS, 2609.15359](https://arxiv.org/abs/2609.15359) (2026-09) | One-sided score max(0, actual − predicted), quantile margin, sliding window, used for memory-aware LLM scheduling | **The closest method.** Uncertain quantity is output length in a cluster, not external VRAM on a desktop | TEXT |
| [Ponder, 2408.00047](https://arxiv.org/abs/2408.00047) | Online memory prediction; with fewer than five samples it uses the highest value plus a static 128 MB; more offset for unfamiliar inputs | **Sparse-data and fallback rules exist** | TEXT |
| [Sizey, 2407.16353](https://arxiv.org/abs/2407.16353) | Several online predictors plus a dynamic offset against underestimation | Adaptive margin exists | ABSTRACT |
| [Take it to the Limit, EuroSys 2021](https://research.google/pubs/take-it-to-the-limit-peak-prediction-driven-resource-overcommitment-in-datacenters/) | Predicts the *future peak* of machine usage to admit work; "peak oracle" as reference | Background peak prediction exists, for CPU in data centres | ABSTRACT |
| [AEGIS, 2508.19073](https://arxiv.org/abs/2508.19073) | Memory feasibility, observation after placement, recovery after OOM, for training jobs | Similar control loop, other setting | ABSTRACT |
| [GPUMemNet, 2602.17817](https://arxiv.org/abs/2602.17817) | Compares analytical, library and learned GPU memory estimators for training | Static estimation is well studied | ABSTRACT |
| [Robust KV management, 2607.16892](https://arxiv.org/abs/2607.16892) | Distributionally robust KV reservation | Another uncertainty method | ABSTRACT |
| [Split conformal, 1604.04173](https://arxiv.org/abs/1604.04173); [CQR, 1905.03222](https://arxiv.org/abs/1905.03222) | Finite-sample coverage, with quantile regression in CQR. **Needs exchangeable data** | Method source | ABSTRACT |
| [Covariate shift, 1904.06019](https://arxiv.org/abs/1904.06019) | Weighted version; needs a known or well estimated likelihood ratio | We cannot estimate it from our data | ABSTRACT |
| [Adaptive conformal, 2106.00170](https://arxiv.org/abs/2106.00170) | Long-run coverage under shift by updating the error level online | Says nothing about the *next* start | ABSTRACT |
| [OOD baseline, 1610.02136](https://arxiv.org/abs/1610.02136) | Detection from classifier probabilities | Not applicable; a rule on engine, driver, architecture and placement is simpler | ABSTRACT |

## 5. Issues and contribution options

State read from the GitHub API on 2026-12-30.

| Issue | State | Relevance and realism |
|---|---|---|
| [#35752](https://github.com/ggml-org/llama.cpp/issues/35752) CUDA on Windows counts other programs' VRAM as free | Open, `bug-unconfirmed`; reproduced by a second user | **Same symptom as ours, other backend.** Reported 62.4 → 3.5 tokens/s. The reporter plans a CUDA pull request. Vulkan is not covered |
| [#19991](https://github.com/ggml-org/llama.cpp/pull/19991) DXGI + PDH free memory for Vulkan | Closed by its author, not merged | **A warning.** A contributor objected: the budget is meant to match the WDDM residency budget, and extra DLLs are unwelcome. Repeating this patch is not realistic without new evidence |
| [#33498](https://github.com/ggml-org/llama.cpp/issues/33498) Large host-visible buffers land in system memory, Vulkan + Windows + ReBAR | Open; reported on NVIDIA; asks whether AMD needs the same fix | **Realistic.** We have AMD data: with 5 GiB dedicated, our process never used more than 47 MiB of shared memory, so the effect is not visible in our runs |
| [#30888](https://github.com/ggml-org/llama.cpp/issues/30888) Buffers in system memory, AMD, no ReBAR | Closed, not planned (stale) | Shows that Windows counters reveal what Vulkan and DXGI hide |
| [#24626](https://github.com/ggml-org/llama.cpp/issues/24626) Absolute budget for `--fit` | Closed, not planned (stale); a user asked again on 2026-12-20, because of the browser | User demand exists, maintainer interest is not shown |
| [#29277](https://github.com/ggml-org/llama.cpp/issues/29277) Budget larger than the heap | Closed, completed | Fixed by a small clamp: small, well-measured fixes are accepted |

**Where to contribute:** extend this project with a small measurement tool first. If it
confirms the gap, the best contribution is evidence for llama.cpp. A standalone library
would duplicate `--fit`. Nothing was posted, and no maintainer was contacted.

## 6. Limits

One session, English sources, code read in part, most papers at abstract level. GitHub
search does not prove that something does not exist.
