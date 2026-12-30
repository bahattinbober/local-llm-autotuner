"""GPU memory readings with an explicit source and accounting scope. Bytes only.

A Reading is never a bare number: two values may only be compared after looking at what
each one counts. Unavailable is None, which is different from a valid zero.
"""

from dataclasses import asdict, dataclass

MIB, GIB = 1 << 20, 1 << 30

# name -> (scope, source, what it counts)
QUANTITIES = {
    "physical_dedicated_capacity_bytes": ("adapter", "Windows display driver registry", "installed VRAM; constant"),
    "adapter_dedicated_usage_bytes": ("adapter", "PDH GPU Adapter Memory / Dedicated Usage", "VRAM in use by all processes"),
    "adapter_shared_usage_bytes": ("adapter", "PDH GPU Adapter Memory / Shared Usage", "system RAM used by the GPU, all processes"),
    "process_dedicated_usage_bytes": ("process", "PDH GPU Process Memory / Dedicated Usage", "VRAM charged to one process"),
    "process_shared_usage_bytes": ("process", "PDH GPU Process Memory / Shared Usage", "GPU system RAM charged to one process"),
    "vulkan_heap_size_bytes": ("heap", "Vulkan memoryHeaps[].size", "heap size; constant"),
    "vulkan_heap_budget_bytes": ("os_budget", "VK_EXT_memory_budget heapBudget", "suggested limit for the reading process"),
    "vulkan_heap_usage_bytes": ("process", "VK_EXT_memory_budget heapUsage", "use by the reading process only"),
    "dxgi_local_budget_bytes": ("os_budget", "DXGI QueryVideoMemoryInfo Budget", "suggested limit for the reading process"),
    "dxgi_local_usage_bytes": ("process", "DXGI QueryVideoMemoryInfo CurrentUsage", "use by the reading process only"),
    "estimated_unused_dedicated_bytes": ("adapter", "derived: capacity - adapter dedicated usage", "estimate, not a measurement"),
    "engine_formula_free_bytes": ("os_budget", "derived: llama.cpp formula on vg_probe values",
                                  "sum over device-local heaps of min(budget, size) - usage; not read from llama.cpp"),
}


@dataclass(frozen=True)
class Reading:
    name: str
    value: int | None
    time: float | None  # Unix seconds, UTC
    process: str        # which process reported it, or "system"
    problem: str | None = None
    detail: str = ""    # e.g. heap index

    @property
    def scope(self):
        return QUANTITIES[self.name][0]

    @property
    def source(self):
        return QUANTITIES[self.name][1]

    def to_json(self):
        return {**asdict(self), "unit": "bytes", "scope": self.scope, "source": self.source}


def reading(name, value, time, process="system", detail="", missing="counter not reported"):
    """Validate a raw value. Invalid input becomes an explicit problem, never a number."""
    if name not in QUANTITIES:
        raise KeyError(name)
    if value is None:
        return Reading(name, None, time, process, missing, detail)
    if isinstance(value, bool) or not isinstance(value, int):
        return Reading(name, None, time, process, f"not an integer: {value!r}", detail)
    if value < 0:
        return Reading(name, None, time, process, f"negative value {value}", detail)
    return Reading(name, value, time, process, None, detail)


def mib(value):
    return "unavailable" if value is None else f"{value / MIB:.0f} MiB"


def adapter_instances(sample, luid):
    """Counter entries that belong to one adapter (luid_<high>_<low>_phys_<n>)."""
    prefix = f"luid_{luid}_phys_".lower()
    return {k: v for k, v in (sample.get("adapters") or {}).items() if k.lower().startswith(prefix)}


def read_counters(sample, luid, process):
    """Adapter and process readings from one harness Monitor sample."""
    now = sample.get("time")
    found = adapter_instances(sample, luid)
    if len(found) == 1:
        entry, why = next(iter(found.values())), "counter not reported"
    else:
        entry, why = {}, f"{len(found)} counter instances for adapter {luid}"
    return [
        reading("adapter_dedicated_usage_bytes", entry.get("dedicated"), now, missing=why),
        reading("adapter_shared_usage_bytes", entry.get("shared"), now, missing=why),
        reading("process_dedicated_usage_bytes", sample.get("vram_process"), now, process),
        reading("process_shared_usage_bytes", sample.get("shared_process"), now, process),
    ]


def read_probe(data, luid, process):
    """Vulkan and DXGI readings from one vg_probe line."""
    if not data or data.get("status") != "ok":
        why = (data or {}).get("error") or "probe gave no answer"
        return [reading(n, None, None, process, missing=why) for n in ("vulkan_heap_budget_bytes", "engine_formula_free_bytes")]
    now, device = data["time_unix_ms"] / 1000, data["device"]
    if device.get("adapter_luid") != luid:
        why = f"probe answered for adapter {device.get('adapter_luid')}, expected {luid}"
        return [reading(n, None, now, process, missing=why) for n in ("vulkan_heap_budget_bytes", "engine_formula_free_bytes")]
    result, free = [], 0
    budgets = {b["index"]: b for b in data["budget"] or []}
    for heap in device["heaps"]:
        if not heap["device_local"]:
            continue
        entry, where = budgets.get(heap["index"], {}), f"heap {heap['index']}"
        why = "VK_EXT_memory_budget not supported" if data["budget"] is None else "heap missing from the budget answer"
        budget = reading("vulkan_heap_budget_bytes", entry.get("budget_bytes"), now, process, where, why)
        usage = reading("vulkan_heap_usage_bytes", entry.get("usage_bytes"), now, process, where, why)
        result += [reading("vulkan_heap_size_bytes", heap["size_bytes"], now, process, where), budget, usage]
        # Same formula as ggml_backend_vk_get_device_memory, including the sum over heaps.
        if free is not None and budget.value is not None and usage.value is not None:
            free += max(0, min(budget.value, heap["size_bytes"]) - usage.value)
        else:
            free = None
    if not result:
        free = None
    result.append(reading("engine_formula_free_bytes", free, now, process, missing="needs budget and usage of every device-local heap"))
    local = (data.get("dxgi") or {}).get("local") or {}
    result.append(reading("dxgi_local_budget_bytes", local.get("budget_bytes"), now, process, missing="DXGI not reported"))
    result.append(reading("dxgi_local_usage_bytes", local.get("usage_bytes"), now, process, missing="DXGI not reported"))
    return result


def value(readings, name, process=None):
    """The single valid value of `name`; None if absent, invalid or ambiguous."""
    found = [r for r in readings if r.name == name and (process is None or r.process == process)]
    return found[0].value if len(found) == 1 else None


def time_spread(readings):
    """Seconds between the oldest and newest reading of one snapshot; None if unknown."""
    times = [r.time for r in readings if r.value is not None and r.time is not None]
    return max(times) - min(times) if len(times) > 1 else None
