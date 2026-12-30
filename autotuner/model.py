"""Model metadata from a GGUF header. Reads the header only, never the weights."""

import json
import os
import re
import struct
from dataclasses import asdict, dataclass
from pathlib import Path

from autotuner import AutotunerError

SCALARS = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
LIMIT = 10_000_000  # sanity bound for counts and string lengths in a damaged file


@dataclass(frozen=True)
class Model:
    name: str
    architecture: str
    sha256: str | None          # from the Ollama blob name; not re-hashed here
    file_bytes: int
    layers: int | None
    trained_context: int | None
    embedding: int | None
    feed_forward: int | None
    heads: int | None
    kv_heads: int | None
    head_dim: int | None
    layer_bytes: tuple           # tensor bytes of each layer
    output_bytes: int            # output and other tensors placed on the GPU with the last step
    token_embedding_bytes: int   # stays in system RAM

    def save(self, path):
        Path(path).write_text(json.dumps({"kind": "autotuner-model", **asdict(self)}, indent=1), "utf-8")


def _header(handle):
    def read(fmt):
        data = handle.read(struct.calcsize("<" + fmt))
        return struct.unpack("<" + fmt, data)[0]

    def count():
        n = read("Q")
        if n > LIMIT:
            raise ValueError("implausible length")
        return n

    def text():
        return handle.read(count()).decode("utf-8", "replace")

    def value(kind):
        if kind == 8:
            return text()
        if kind == 9:
            inner = read("I")
            items = [value(inner) for _ in range(count())]
            return items if len(items) <= 1024 else None  # vocabulary lists are not needed
        return read(SCALARS[kind])

    if handle.read(4) != b"GGUF":
        raise ValueError("not a GGUF file")
    if read("I") not in (2, 3):
        raise ValueError("unsupported GGUF version")
    tensors, pairs = count(), count()
    meta = {}
    for _ in range(pairs):
        key = text()
        meta[key] = value(read("I"))
    entries = []
    for _ in range(tensors):
        name = text()
        dims = read("I")
        if dims > 8:
            raise ValueError("implausible tensor")
        for _ in range(dims):
            read("Q")
        read("I")
        entries.append((name, read("Q")))
    return meta, entries, handle.tell()


def read_gguf(path, name=None):
    path = Path(path)
    try:
        size = path.stat().st_size
        with open(path, "rb") as handle:
            meta, entries, end = _header(handle)
    except OSError as error:
        raise AutotunerError(f"cannot read model file: {error.strerror}") from error
    except (ValueError, KeyError, struct.error, MemoryError) as error:
        raise AutotunerError(f"{path.name} has no readable GGUF header: {error}") from error
    # Tensor sizes from the distance between offsets, so no table of quantization formats is needed.
    alignment = meta.get("general.alignment", 32)
    data = size - (end + alignment - 1) // alignment * alignment
    entries.sort(key=lambda e: e[1])
    sizes = {a[0]: b - a[1] for a, b in zip(entries, [e[1] for e in entries[1:]] + [data])}
    if not entries or min(sizes.values()) < 0:
        raise AutotunerError(f"{path.name} is incomplete: tensors reach past the end of the file")

    arch = meta.get("general.architecture", "unknown")
    number = lambda key: v if isinstance(v := meta.get(f"{arch}.{key}"), int) else None
    layers, embedding, heads = number("block_count"), number("embedding_length"), number("attention.head_count")
    head_dim = number("attention.key_length") or (embedding // heads if embedding and heads else None)
    if number("attention.value_length") not in (None, head_dim):
        head_dim = None  # K and V of different size: our KV formula does not cover it
    per_layer = [0] * (layers or 0)
    other = 0
    for tensor, count in sizes.items():
        match = re.match(r"blk\.(\d+)\.", tensor)
        if match and int(match[1]) < len(per_layer):
            per_layer[int(match[1])] += count
        elif tensor != "token_embd.weight":
            other += count
    token = sizes.get("token_embd.weight", 0)
    if "output.weight" not in sizes:
        other += token  # tied weights: the engine keeps a second copy on the GPU
    digest = re.fullmatch(r"sha256-([0-9a-f]{64})", path.name)
    return Model(name or meta.get("general.name") or path.stem, arch, digest[1] if digest else None, size, layers,
                 number("context_length"), embedding, number("feed_forward_length"), heads,
                 number("attention.head_count_kv") or heads, head_dim, tuple(per_layer), other, token)


def ollama_blob(name, root=None):
    """Path of an installed Ollama model. Read-only."""
    root = Path(root or os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    base, _, tag = name.partition(":")
    if not re.fullmatch(r"[\w.-]+", base) or not re.fullmatch(r"[\w.-]*", tag) or ".." in (base, tag):
        return None
    manifest = root / "manifests" / "registry.ollama.ai" / "library" / base / (tag or "latest")
    if not manifest.is_file():
        return None
    for layer in json.loads(manifest.read_text("utf-8")).get("layers", []):
        if layer.get("mediaType") == "application/vnd.ollama.image.model":
            return root / "blobs" / layer["digest"].replace(":", "-")
    return None


def load_model(source, root=None):
    """`source`: a GGUF file, saved metadata (.json) or an installed Ollama name such as qwen3:4b."""
    path = Path(source)
    if path.suffix == ".json" and path.is_file():
        try:
            data = json.loads(path.read_text("utf-8"))
            if data.pop("kind") != "autotuner-model":
                raise KeyError("kind")
            return Model(**{**data, "layer_bytes": tuple(data["layer_bytes"])})
        except (KeyError, TypeError, ValueError) as error:
            raise AutotunerError(f"{path.name} is not saved model metadata") from error
    if path.is_file():
        return read_gguf(path)
    blob = ollama_blob(source, root)
    if blob:
        return read_gguf(blob, source)
    raise AutotunerError(f"model {source!r} not found. Give a .gguf file, a metadata .json file or an installed Ollama name such as qwen3:4b")
