# Phase 2B Telemetry Schema

All values are integers in **bytes**. MiB = 2^20, GiB = 2^30; conversion happens only in
reports. Definitions in code: `QUANTITIES` in `experiments/phase_2b/telemetry.py`.

## 1. Quantities

| Name | Describes | Source | Note |
|---|---|---|---|
| `physical_dedicated_capacity_bytes` | Adapter | Driver registry | In the manifest as `gpu.physical_dedicated_bytes` |
| `adapter_dedicated_usage_bytes` | Adapter, all processes | Counter `GPU Adapter Memory` | Basis for "external use" |
| `adapter_shared_usage_bytes` | Adapter, all processes | Same | System RAM, not VRAM |
| `process_dedicated_usage_bytes` | One process | Counter `GPU Process Memory` | Holder only |
| `process_shared_usage_bytes` | One process | Same | A rise suggests a spill |
| `vulkan_heap_size_bytes` | Heap | Vulkan | Constant |
| `vulkan_heap_budget_bytes` | OS suggestion to the reading process | `VK_EXT_memory_budget` | **Not free memory** |
| `vulkan_heap_usage_bytes` | Reading process | Same | Other programs are not included |
| `dxgi_local_budget_bytes`, `dxgi_local_usage_bytes` | Same two ideas, through DXGI | `QueryVideoMemoryInfo` | Matched by LUID |
| `estimated_unused_dedicated_bytes` | Adapter | Capacity − adapter use | **Estimate**; defined, not yet calculated in reports |
| `engine_formula_free_bytes` | OS suggestion | Sum over device-local heaps of min(budget, size) − usage | Derived with the llama.cpp formula |

**Never add per-process values.** Shared allocations are charged to each process that uses
them. In Phase 1 the sum was 3.12 GiB while the adapter held 1.05 GiB.

**Never add device-local heaps silently.** They can be views of the same VRAM. Heaps are
reported one by one; only `engine_formula_free_bytes` adds them, because llama.cpp does.

## 2. One reading

| Field | Meaning |
|---|---|
| `name`, `value`, `unit`, `scope`, `source` | As above |
| `time` | Unix seconds, UTC; for counters the time of arrival |
| `process` | `system`, `holder`, `persistent probe` or `fresh probe` |
| `detail` | For example `heap 0` |
| `problem` | Reason why `value` is null |

A valid zero has `value: 0` and `problem: null`. Missing, negative or non-integer input has
`value: null` and a problem.

**Adapter identity.** Vulkan LUID, DXGI adapter and counter instance
(`luid_<high>_<low>_phys_<n>`) must match. A different or ambiguous adapter gives a missing
value, never a substitute. The LUID changes at restart, so it is valid within one run.

**Time.** Readings of one snapshot must lie within 3 s; otherwise the row is kept, but not
used.

## 3. Files of one run

`experiments/phase_2b/raw/<run>/` (not in Git)

| File | Content |
|---|---|
| `manifest.json` | Schema 2: configuration, environment, quantities, status, `synthetic` |
| `rows.jsonl` | One snapshot per line; also notes on steps that were not attempted |
| `report.json`, `report.md` | Analysis, warnings, limitations |

## 4. Manifest environment

Every field is `{status, value, source}` or `{status, value: null, reason}`. Status: `ok`,
`unavailable`, `ambiguous`, `mismatch`.

| Section | Fields |
|---|---|
| Top level | `collector_version`, `collected_at` (UTC), `os` |
| `gpu` | `name`, `vendor_id`, `device_id`, `windows_driver_version`, `vendor_software_version`, `physical_dedicated_bytes` |
| `vulkan` | `loader_api_version`, `device_api_version`, `driver_version_raw`, `driver_name`, `driver_info`, `device_uuid`, `adapter_luid`, `heaps`, `memory_budget_extension` |
| `files_sha256` | Harness: engine, Vulkan backend library, model. Phase 2B: the two helpers |

`windows_driver_version` (32.0.x) and Vulkan's `driver_version_raw` use different numbering
schemes and must not be compared. The loader and the device have separate API versions.

Schema 1 is every manifest without `schema_version`. The loader reports its environment as
null, because it was never recorded.
