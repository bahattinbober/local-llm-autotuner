# Environment Inventory

Inspected: 2026-12-29, read-only, no model loaded, no GPU inference.
Values are snapshots. Free memory and versions will change.

Labels: **VERIFIED** (read from the system), **INFERRED** (derived, not read
directly), **UNKNOWN** (not measured).

## Windows host

| Item | Value | Label |
|---|---|---|
| OS | Windows 11 Pro, 10.0.26300 | VERIFIED |
| CPU | AMD Ryzen 7 5700X, 8 cores / 16 threads, 32 MiB L3 | VERIFIED |
| RAM | 2 × 8 GiB at 3200 MT/s; 15.92 GiB visible | VERIFIED |
| RAM type | DDR4 (SMBIOS type 26) | VERIFIED |
| Free RAM at inspection | 8.15 GiB | VERIFIED snapshot |
| Memory channel mode | Two modules, probably dual channel | INFERRED |
| Disk | 1 TB NVMe SSD; 316 GiB free on C:, 211 GiB free on D: | VERIFIED |
| Pagefile | 11,776 MiB allocated, 51 MiB in use | VERIFIED snapshot |

**Differs from the expected value:** the disk is 1 TB, not 512 GB.

## GPU, native Windows

| Item | Value | Label |
|---|---|---|
| GPU | AMD Radeon RX 9060 XT, PCI device 0x7590 | VERIFIED |
| Dedicated VRAM | 8,539,602,944 bytes = 7.95 GiB | VERIFIED |
| Driver | 32.0.31044.16 (Radeon Software 26.10.44) on 2026-12-29; **32.0.32031.5009 (26.12.1) on 2026-12-30** | VERIFIED |
| Vulkan | Loader 1.4.341, device API 1.4.349, AMD proprietary (LLPC) | VERIFIED |
| Vulkan features | `VK_KHR_cooperative_matrix`, `shaderFloat16`, `VK_EXT_memory_budget`, subgroup 32–64 | VERIFIED |
| Maximum single allocation | 2 GiB (`maxMemoryAllocationSize`) | VERIFIED |
| Device-local heap budget | 7.10 GiB | VERIFIED snapshot |
| Dedicated memory already in use | 0.94 GiB with no model loaded | VERIFIED snapshot |
| Architecture | gfx1200. Not queried here; ollama#14439 reports it for the same GPU | INFERRED |
| Resizable BAR | Probably on: the whole 7.95 GiB heap has a host-visible type and there is no separate 256 MiB heap | INFERRED |
| HIP runtime | `amdhip64_6.dll` and `amdhip64_7.dll` present | VERIFIED |
| ROCm/HIP SDK | Not at the default path; `HIP_PATH` unset | VERIFIED |
| Working HIP inference | Not tested | UNKNOWN |
| Implicit Vulkan layers | Steam overlay and Steam Fossilize | VERIFIED |
| GPU temperature, clocks, board power | Readable through the installed AMD driver library (`atiadlxx.dll`), read-only; chip-only power unsupported. Added for Phase 1B | VERIFIED (idle machine) |

`Win32_VideoController.AdapterRAM` reports about 4 GiB. That field is 32-bit and
wrong for this card; the driver registry value above is used instead.

Usable VRAM is therefore about 7.0 GiB, not 8 GB, while the desktop is running.

Windows performance counters `GPU Adapter Memory` and `GPU Process Memory`
expose dedicated and shared usage separately. This makes it possible to detect a
spill into system memory without vendor tools.

## WSL2 (virtual hardware)

| Item | Value | Label |
|---|---|---|
| Distribution | Ubuntu 24.04.5 LTS, kernel 6.18.58.1 | VERIFIED |
| CPU / RAM seen by WSL | 16 threads / 7.7 GiB, 2 GiB swap | VERIFIED |
| GPU paravirtualization | `/dev/dxg` and `/dev/dri` present | VERIFIED |
| ROCm kernel interface | `/dev/kfd` absent; `rocminfo` not installed | VERIFIED |
| Vulkan in WSL | `vulkaninfo` not installed | UNKNOWN |
| Tools | git 2.43.0, Python 3.12.3, uv, cmake, gcc present | VERIFIED |

Nothing measured in WSL may be used as evidence about native Windows GPU
behaviour.

## Tools on Windows

| Tool | State |
|---|---|
| git | 2.56.1 |
| Python | 3.12.10 |
| uv | 0.13.12 |
| GitHub CLI | Installed |
| Ollama | 0.40.26, running in the background, no model loaded |
| cmake | Not found |
| Standalone llama.cpp (`llama-bench`, `llama-cli`, `llama-server`) | Not found on PATH or in the searched user folders |
| Ollama's bundled `llama-server.exe` | Present, with Vulkan and ROCm 7.1 libraries; no `llama-bench` |

## Local models

Only GGUF headers were parsed. Tensor data was not loaded.

| Ollama name | Header name | Architecture | Layers | File | Trained context |
|---|---|---|---|---|---|
| `qwen3:4b` | Qwen3 4B Thinking 2507 | `qwen3` | 36 | 2.33 GiB, Q4_K_M | 262,144 |
| `qwen3:8b` | Qwen3 8B | `qwen3` | 36 | 4.87 GiB, Q4_K_M | 40,960 |
| `qwen3.5:4b` | Qwen3.5 4B (hybrid, recurrent + attention) | `qwen35` | 32 | 2.47 GiB, Q4_K_M, plus vision projector | 262,144 |
| `nomic-embed-text` | Embedding model, header not read | – | – | 0.26 GiB | – |

Digests (first 12 hex digits of the Ollama blob name, not re-hashed):
`qwen3:4b` 3e4cb1417446, `qwen3:8b` a3de86cd1c13, `qwen3.5:4b` a9d0a3e1d8c9.

The `qwen3` blobs are valid GGUF v3 files with standard metadata. Whether a
standalone llama.cpp build loads them is **UNVERIFIED** until a smoke test.

## Memory estimate

Both `qwen3` models have 8 KV heads of dimension 128 in 36 layers:

```
bytes per token = layers × 2 (K and V) × kv_heads × head_dim × bytes_per_value
                = 36 × 2 × 8 × 128 × 2 (f16) = 147,456 bytes = 144 KiB
```

Weights + f16 KV cache in GiB, **calculated, not measured**. Compute buffers and
driver overhead are not included.

| Context | qwen3:4b | qwen3:8b |
|---|---|---|
| 4,096 | 2.89 | 5.43 |
| 8,192 | 3.45 | 5.99 |
| 16,384 | 4.58 | 7.12 |
| 32,768 | 6.83 | 9.37 |

So `qwen3:4b` is far from the VRAM limit at 8K. `qwen3:8b` reaches it between 8K
and 16K.

## Update for Phase 1 (2026-12-29)

| Item | Value | Label |
|---|---|---|
| Ollama's `llama-server` | Runs standalone; version 1.2.0-dev, commit `868803eb5`; valid Windows signature | VERIFIED |
| Its Vulkan backend | Not found by default; works when `GGML_BACKEND_PATH` names `vulkan/ggml-vulkan.dll` | VERIFIED |
| Device reported by the engine | Vulkan0, 8144 MiB, 7272 MiB free | VERIFIED snapshot |
| `qwen3:4b` file | SHA-256 matches its blob name; Apache-2.0 license layer | VERIFIED |
| Per-process GPU memory counters | Work without administrator rights, about one sample per 1.4 s | VERIFIED |
| Model loads in this engine | `qwen3:4b`: yes, 37/37 layers on Vulkan (Phase 1A). `qwen3:8b`: yes, 37/37 at capacity 4352, but no request was completed (Phase 1B) | VERIFIED |
