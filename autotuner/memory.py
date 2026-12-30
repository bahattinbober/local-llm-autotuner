"""Memory feasibility before anything is loaded.

Every number carries its evidence:
  engine      computed by the engine itself and recorded in a log
  analytical  exact arithmetic on GGUF metadata; checked against three engine logs
  empirical   fitted to, or taken from, few measurements
  unknown     not available; such a candidate is never called feasible
"""

from dataclasses import dataclass

from autotuner.candidates import KV_TYPES

MIB = 1 << 20
STANDARD_KV = {"qwen3", "qwen2", "llama"}  # one KV pair per layer, same size everywhere
COMPUTE_FITTED = {"qwen3"}
OVERHEAD_FULL_MIB = 150      # largest of 16 processes, 53-150 MiB (Phase 2A)
OVERHEAD_PARTIAL_MIB = 539   # larger of two processes, 335 and 539 MiB
MARGIN_MIB = 358             # 0.35 GiB for growth of other programs, rule of the recovery run
RAM_EXTRA_MIB = 256

FEASIBLE, REJECTED, UNKNOWN = "FEASIBLE", "REJECTED", "NEEDS_MEASUREMENT"


@dataclass(frozen=True)
class Part:
    name: str
    mib: float | None
    evidence: str
    note: str = ""


@dataclass(frozen=True)
class Assessment:
    status: str
    parts: tuple        # GPU memory parts of our process
    total_mib: float | None
    reasons: tuple

    @property
    def process_mib(self):
        return None if any(p.mib is None for p in self.parts) else sum(p.mib for p in self.parts)


def layers_on_gpu(config, model):
    """(repeating layers on the GPU, everything on the GPU)."""
    if model.layers is None:
        return None, None
    wanted = model.layers + 1 if config.gpu_layers is None else min(config.gpu_layers, model.layers + 1)
    return max(0, wanted - 1), wanted == model.layers + 1  # the output counts as one layer


def gpu_parts(config, model):
    count, full = layers_on_gpu(config, model)
    if count is None:
        return (Part("weights", None, "unknown", "layer count missing in the model file"),)
    on_gpu = config.gpu_layers is None or config.gpu_layers > 0
    weights = sum(model.layer_bytes[model.layers - count:]) + (model.output_bytes if on_gpu else 0)
    parts = [Part("weights", weights / MIB, "analytical")]

    if model.architecture in STANDARD_KV and model.kv_heads and model.head_dim:
        per_token = model.kv_heads * model.head_dim * (KV_TYPES[config.kv_type_k] + KV_TYPES[config.kv_type_v])
        parts.append(Part("KV cache", count * per_token * config.context / MIB, "analytical"))
    else:
        parts.append(Part("KV cache", None, "unknown", f"no KV formula for architecture {model.architecture}"))

    if model.architecture in COMPUTE_FITTED and all((model.embedding, model.feed_forward, model.heads, model.head_dim)):
        ubatch = min(config.ubatch or 512, config.context)
        heads = model.heads * model.head_dim
        size = ubatch * (model.embedding + 4 * heads + 2 * model.feed_forward) * 4 + 2 * ubatch * config.context
        note = "fitted to two qwen3 models"
        if config.flash_attention == "off":  # attention scores; above the single measured case
            size += 4 * ubatch * config.context * model.heads
            note += "; upper estimate without flash attention"
        if not full:
            size *= 1.25  # 102.88 measured against 83.25 MiB
            note += "; +25% for partial offload, one case"
        parts.append(Part("compute buffer", size / MIB, "empirical", note))
    else:
        parts.append(Part("compute buffer", None, "unknown", f"never measured for architecture {model.architecture}"))
    parts.append(Part("driver overhead", OVERHEAD_FULL_MIB if full else OVERHEAD_PARTIAL_MIB, "empirical", "largest observed value"))
    return tuple(parts)


def ram_need_mib(config, model):
    """Upper estimate of system RAM. The weights file is mapped even with full offload."""
    count, _ = layers_on_gpu(config, model)
    if count is None or model.architecture not in STANDARD_KV or not model.kv_heads or not model.head_dim:
        return None
    per_token = model.kv_heads * model.head_dim * (KV_TYPES[config.kv_type_k] + KV_TYPES[config.kv_type_v])
    return model.file_bytes / MIB + (model.layers - count) * per_token * config.context / MIB + RAM_EXTRA_MIB


def assess(config, model, hardware, measured=None):
    """`measured`: (peak process MiB, source) of exactly this configuration, if it was run."""
    parts = (Part("process peak", measured[0], "measured", measured[1]),) if measured else gpu_parts(config, model)
    missing = [f"{p.name}: {p.note}" for p in parts if p.mib is None]
    for key, text in (("vram_limit_mib", "VRAM limit of this machine"), ("vram_used_mib", "VRAM used by other programs"),
                      ("ram_free_mib", "free system RAM"), ("min_free_ram_mib", "RAM limit of this machine")):
        if getattr(hardware, key) is None:
            missing.append(f"unknown: {text}")
    ram = ram_need_mib(config, model)
    if ram is None:
        missing.append("unknown: system RAM need")
    known = sum(p.mib for p in parts if p.mib is not None)
    refused = []
    # What is known may already be too much, even if other parts are missing.
    if hardware.vram_limit_mib is not None and known + (hardware.vram_used_mib or 0) + MARGIN_MIB > hardware.vram_limit_mib:
        refused.append(f"GPU memory: {known:.0f} MiB for the model + {hardware.vram_used_mib or 0:.0f} other programs + {MARGIN_MIB} margin "
                       f"> limit {hardware.vram_limit_mib:.0f} MiB")
    if None not in (ram, hardware.ram_free_mib, hardware.min_free_ram_mib) and hardware.ram_free_mib - ram < hardware.min_free_ram_mib:
        refused.append(f"system RAM: {hardware.ram_free_mib:.0f} MiB free - {ram:.0f} needed < {hardware.min_free_ram_mib:.0f} MiB reserve")
    total = None if missing else known + hardware.vram_used_mib + MARGIN_MIB
    if refused:
        return Assessment(REJECTED, parts, total, tuple(refused))
    if missing:
        return Assessment(UNKNOWN, parts, None, tuple(missing))
    return Assessment(FEASIBLE, parts, total, (f"{total:.0f} MiB including margin fits the limit of {hardware.vram_limit_mib:.0f} MiB; an estimate, not a guarantee",))
