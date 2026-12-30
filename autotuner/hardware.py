"""Hardware description: saved file or a read-only look at this machine.

Nothing here starts a GPU workload. Unknown values are None.
"""

import json
import platform
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

from autotuner import AutotunerError

HARNESS = Path(__file__).resolve().parent.parent / "experiments" / "phase_1"
MIB = 1 << 20

QUERY = r"""
$o = @{ cores = $null; ram_total = $null; ram_free = $null; vram_used = $null }
try { $o.cores = [int](Get-CimInstance Win32_Processor | Measure-Object NumberOfCores -Sum).Sum } catch {}
try { $m = Get-CimInstance Win32_OperatingSystem; $o.ram_total = [long]$m.TotalVisibleMemorySize * 1024; $o.ram_free = [long]$m.FreePhysicalMemory * 1024 } catch {}
try { $o.vram_used = [long]((Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage' -ErrorAction Stop).CounterSamples | Measure-Object CookedValue -Maximum).Maximum } catch {}
$o | ConvertTo-Json -Compress
"""


@dataclass(frozen=True)
class Hardware:
    os: str
    gpu: str | None = None
    vendor_id: int | None = None
    driver: str | None = None
    backend: str = "vulkan"
    vram_mib: float | None = None
    vram_used_mib: float | None = None      # by other programs, at the time of the snapshot
    ram_mib: float | None = None
    ram_free_mib: float | None = None
    physical_cores: int | None = None
    # Safety limits belong to one machine. There is no universal default.
    vram_limit_mib: float | None = None
    min_free_ram_mib: float | None = None
    note: str = ""

    def save(self, path):
        Path(path).write_text(json.dumps({"kind": "autotuner-hardware", **asdict(self)}, indent=1), "utf-8")


def load_hardware(path):
    try:
        data = json.loads(Path(path).read_text("utf-8"))
        if data.pop("kind") != "autotuner-hardware":
            raise KeyError("kind")
        hardware = Hardware(**data)
    except OSError as error:
        raise AutotunerError(f"cannot read {path}: {error.strerror}") from error
    except (KeyError, TypeError, ValueError) as error:
        raise AutotunerError(f"{path} is not a saved hardware description") from error
    for key in ("vram_mib", "vram_used_mib", "ram_mib", "ram_free_mib", "vram_limit_mib", "min_free_ram_mib"):
        value = getattr(hardware, key)
        if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0):
            raise AutotunerError(f"{path}: {key} must be a non-negative number or null")
    if hardware.vram_limit_mib and hardware.vram_mib and hardware.vram_limit_mib > hardware.vram_mib:
        raise AutotunerError(f"{path}: vram_limit_mib is larger than the card")
    return hardware


def harness_module(name):
    """Import a Phase 1 module from the repository checkout."""
    if not (HARNESS / f"{name}.py").is_file():
        raise AutotunerError("this function needs the repository checkout (experiments/phase_1)")
    if str(HARNESS) not in sys.path:
        sys.path.insert(0, str(HARNESS))
    return __import__(name)


def detect(adapters=None, query=None):
    """Read-only detection. Only Windows is implemented."""
    system = platform.system()
    if system != "Windows" and adapters is None:
        return Hardware(platform.platform(), note=f"automatic detection is not implemented on {system}; write a hardware file")
    if adapters is None:
        adapters = harness_module("fingerprint").read_display_adapters()
    cards = [a for a in adapters if a["vendor_id"] is not None]
    card = cards[0] if len(cards) == 1 else {}
    note = "" if len(cards) == 1 else f"{len(cards)} GPUs found; none was chosen. Write a hardware file for the one to use."
    if query is None:
        try:
            query = json.loads(subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", QUERY],
                                              capture_output=True, text=True, timeout=60).stdout)
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError):
            query = {}
    mib = lambda v: None if v is None else round(v / MIB)
    return Hardware(platform.platform(), card.get("name"), card.get("vendor_id"), card.get("driver_version"), "vulkan",
                    mib(card.get("dedicated_bytes")), mib(query.get("vram_used")) if card else None,
                    mib(query.get("ram_total")), mib(query.get("ram_free")), query.get("cores") or None, note=note)


def support(hardware):
    """(level, explanation) of this platform."""
    if hardware.backend == "vulkan" and hardware.os.startswith("Windows") and hardware.vendor_id == 0x1002:
        if hardware.gpu == "AMD Radeon RX 9060 XT":
            return "measured", "the platform of the recorded experiments"
        return "experimental", "same backend, but this GPU was never measured"
    if hardware.backend in ("vulkan", "cuda", "rocm", "metal", "cpu"):
        return "unsupported", f"{hardware.backend} on this platform was never tested; estimates may be wrong"
    return "unsupported", f"unknown backend {hardware.backend!r}"
