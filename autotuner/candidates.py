"""Configurations, validity rules and a bounded candidate list.

Rules come from llama.cpp commit 868803eb5 (common/arg.cpp, src/llama-context.cpp).
"""

import hashlib
import json
from dataclasses import asdict, dataclass

from autotuner import AutotunerError

ENGINE_COMMIT = "868803eb5"
KV_TYPES = {"f16": 2.0, "q8_0": 34 / 32, "q4_0": 18 / 32}  # bytes per value, block overhead included
MAX_CANDIDATES = 16


@dataclass(frozen=True)
class Config:
    """None means that the engine decides."""

    context: int
    gpu_layers: int | None = None
    batch: int | None = None
    ubatch: int | None = None
    flash_attention: str = "auto"
    kv_type_k: str = "f16"
    kv_type_v: str = "f16"
    threads: int | None = None
    fit: bool = False

    @property
    def id(self):
        """Stable short name: the same settings always get the same ID."""
        return "c" + hashlib.sha256(json.dumps(asdict(self), sort_keys=True).encode()).hexdigest()[:7]

    def arguments(self):
        """llama-server arguments. Only settings we know or choose are written."""
        args = ["--ctx-size", str(self.context), "--parallel", "1", "--fit", "on" if self.fit else "off"]
        for flag, value in (("--gpu-layers", self.gpu_layers), ("--batch-size", self.batch), ("--ubatch-size", self.ubatch), ("--threads", self.threads)):
            if value is not None:
                args += [flag, str(value)]
        return args + ["--flash-attn", self.flash_attention, "--cache-type-k", self.kv_type_k, "--cache-type-v", self.kv_type_v]

    def label(self):
        layers = "auto" if self.gpu_layers is None else self.gpu_layers
        return (f"layers={layers} batch={self.batch or 'default'} ubatch={self.ubatch or 'default'} "
                f"flash={self.flash_attention} kv={self.kv_type_k}/{self.kv_type_v}{' fit' if self.fit else ''}")


def from_arguments(args):
    """Config from llama-server arguments, as stored in experiment manifests."""
    known = {"--ctx-size": "context", "--gpu-layers": "gpu_layers", "--batch-size": "batch", "--ubatch-size": "ubatch", "--threads": "threads",
             "--flash-attn": "flash_attention", "--cache-type-k": "kv_type_k", "--cache-type-v": "kv_type_v", "--fit": "fit"}
    found = {"fit": True}  # the engine default
    for flag, value in zip(args, args[1:]):
        if flag in known:
            name = known[flag]
            found[name] = value == "on" if name == "fit" else value if name in ("flash_attention", "kv_type_k", "kv_type_v") else int(value)
    if "context" not in found:
        raise AutotunerError("configuration has no --ctx-size")
    return Config(**found)


def problems(config, model, required_context):
    """Reasons why this configuration must not be used; empty if none."""
    found = []
    if config.context < required_context:
        found.append(f"context {config.context} is below the required {required_context}")
    if model.trained_context and config.context > model.trained_context:
        found.append(f"context {config.context} exceeds the trained context {model.trained_context}")
    if config.context % 256:
        found.append("context must be a multiple of 256; the engine would round it")
    if config.gpu_layers is not None and config.gpu_layers < 0:
        found.append("negative GPU layer count")
    for name in ("batch", "ubatch", "threads"):
        value = getattr(config, name)
        if value is not None and value < 1:
            found.append(f"{name} must be positive")
    if config.ubatch and config.batch and config.ubatch > config.batch:
        found.append(f"microbatch {config.ubatch} is larger than batch {config.batch}; the engine would shrink it")
    if config.batch and config.batch > config.context:
        found.append(f"batch {config.batch} is larger than the context; the engine would shrink it")
    if config.flash_attention not in ("on", "off", "auto"):
        found.append(f"unknown flash attention mode {config.flash_attention!r}")
    for kind in (config.kv_type_k, config.kv_type_v):
        if kind not in KV_TYPES:
            found.append(f"KV type {kind!r} is not supported by this tool")
    if config.kv_type_v != "f16" and config.flash_attention != "on":
        found.append("a quantized V cache requires flash attention")
    return found


def generate(model, required_context, physical_cores=None, allow_kv_quantization=False, partial_offload=False):
    """Bounded list, most informative first. Every entry differs from a base in few settings."""
    if required_context < 1:
        raise AutotunerError("the required context must be positive")
    context = -(-required_context // 256) * 256  # round up, never down
    if model.trained_context and context > model.trained_context:
        raise AutotunerError(f"required context {required_context} exceeds what {model.name} was trained for ({model.trained_context}). "
                             "The context is never reduced automatically.")
    steps = (model.layers or 0) + 1       # the output counts as one layer
    full = max(99, steps)                 # "all layers", written as in the recorded runs
    batch = min(2048, context)

    def config(**changes):
        return Config(**{"context": context, "gpu_layers": full, "batch": batch, "ubatch": min(512, batch),
                         "flash_attention": "on", "threads": physical_cores, **changes})

    result = [Config(context, fit=True)]  # what the user gets without tuning; the main baseline
    result += [config(ubatch=u) for u in (512, 256, 128, 1024) if u <= batch]
    result.append(config(flash_attention="off"))
    if allow_kv_quantization:
        result += [config(kv_type_k="q8_0", kv_type_v="q8_0", ubatch=u) for u in (512, 128) if u <= batch]
        result.append(config(kv_type_k="q8_0", kv_type_v="q8_0", flash_attention="off"))
    if partial_offload and model.layers:
        result += [config(gpu_layers=round(steps * share)) for share in (0.85, 0.65, 0.4)]
    return list(dict.fromkeys(result))[:MAX_CANDIDATES]
