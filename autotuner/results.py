"""Benchmark results. One dataset is one run; datasets are never pooled."""

import json
from dataclasses import dataclass, field
from pathlib import Path

from autotuner import AutotunerError
from autotuner.candidates import from_arguments

CATALOG = Path(__file__).resolve().parent.parent / "experiments" / "catalog.json"


@dataclass
class Observation:
    block: int
    depth: int
    generated: int
    decode_tps: float
    prefill_tps: float
    vram_mib: float | None      # peak of our process
    interference: bool | None


@dataclass
class Dataset:
    name: str
    synthetic: bool
    status: str
    model_name: str
    model_sha256: str | None
    engine: str | None
    driver: str | None
    context: int
    method: str                  # experiment design; different designs are not comparable
    configs: dict = field(default_factory=dict)       # profile name -> Config
    observations: dict = field(default_factory=dict)  # profile name -> [Observation]
    excluded: list = field(default_factory=list)      # what was not used, and why

    @property
    def label(self):
        return "SYNTHETIC" if self.synthetic else "measured"

    def key(self):
        """Everything that must be equal before two datasets may be compared."""
        return {"model": self.model_sha256, "engine": self.engine, "driver": self.driver, "context": self.context,
                "method": self.method, "synthetic": self.synthetic}

    def differences(self, other):
        mine, theirs = self.key(), other.key()
        return [f"{k}: {mine[k]} / {theirs[k]}" for k in mine if mine[k] != theirs[k] or mine[k] is None]


def _environment_driver(manifest):
    item = ((manifest.get("environment") or {}).get("gpu") or {}).get("windows_driver_version") or {}
    return item.get("value")


def read_dataset(manifest_path, rows_path, name, driver=None):
    try:
        manifest = json.loads(Path(manifest_path).read_text("utf-8"))
        rows = [json.loads(line) for line in Path(rows_path).read_text("utf-8").splitlines() if line.strip()]
        cfg = manifest["config"]
        common = cfg["common_args"]
        configs = {p: from_arguments([*common, *d["args"]]) for p, d in cfg["profiles"].items()}
        data = Dataset(name, bool(manifest.get("synthetic")), manifest["status"], cfg["model_name"], cfg.get("model_sha256"), cfg.get("engine_commit"),
                       driver or _environment_driver(manifest), next(iter(configs.values())).context, cfg["experiment_id"], configs)
        for row in rows:
            if row["kind"] != "measured":
                continue
            where = f"block {row['block']}, {row['profile']}, depth {row['depth']}"
            if not row["valid"] or not row["metrics"]:
                data.excluded.append(f"{where}: invalid ({'; '.join(row['problems']) or 'no metrics'})")
            elif row.get("interference"):
                data.excluded.append(f"{where}: other GPU activity during the measurement")
            else:
                peak = (row.get("telemetry") or {}).get("peak_vram_process_gib")
                m = row["metrics"]
                data.observations.setdefault(row["profile"], []).append(Observation(
                    row["block"], row["depth"], m["generated_tokens"], m["decode_tps"], m["prefill_tps"],
                    None if peak is None else peak * 1024, row.get("interference")))
    except OSError as error:
        raise AutotunerError(f"cannot read results {name}: {error.strerror}") from error
    except (KeyError, TypeError, ValueError, StopIteration) as error:
        raise AutotunerError(f"results {name} are not in the harness format: {type(error).__name__} {error}") from error
    return data


def catalog(path=CATALOG):
    path = Path(path)
    if not path.is_file():
        return {}
    entries = json.loads(path.read_text("utf-8"))["datasets"]
    return {name: read_dataset(path.parent / e["manifest"], path.parent / e["rows"], name, e["driver"]) for name, e in entries.items()}


def load_results(source):
    """`source`: a catalog name such as phase-1a, or a run directory of the harness."""
    path = Path(source)
    if path.is_dir():
        return read_dataset(path / "manifest.json", path / "results.jsonl", path.name)
    known = catalog()
    if source in known:
        return known[source]
    raise AutotunerError(f"results {source!r} not found. Known: {', '.join(known) or 'none'}; or give a run directory with manifest.json and results.jsonl")


def config_by_id(dataset, wanted):
    for profile, config in dataset.configs.items():
        if wanted in (config.id, profile):
            return profile, config
    listing = ", ".join(f"{c.id} ({p})" for p, c in dataset.configs.items())
    raise AutotunerError(f"configuration {wanted!r} is not in {dataset.name}. Available: {listing}")
