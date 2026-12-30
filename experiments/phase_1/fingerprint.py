"""Environment fingerprint and manifest schema. Standard library only.

Every field is {"status", "value", "source"} or {"status", "value": None, "reason"}, so a
missing value is always visible and never looks like zero. The display adapter is never
guessed: with several candidates and no selector, the GPU fields are "ambiguous".
"""

import json
import platform
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

MANIFEST_SCHEMA_VERSION = 2  # manifests without the field are version 1 (Phase 1)
COLLECTOR_VERSION = "2b.1"
DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
PROBE_PATH = Path(__file__).resolve().parent.parent / "phase_2b" / "build" / "vg_probe.exe"


def known(value, source):
    return {"status": "ok", "value": value, "source": source}


def missing(reason, status="unavailable"):
    return {"status": status, "value": None, "reason": reason}


def field(value, source):
    return missing(f"not reported by {source}") if value is None else known(value, source)


def parse_selector(text):
    """'1002:7590' -> (0x1002, 0x7590); None stays None."""
    if text is None:
        return None
    match = re.fullmatch(r"([0-9a-fA-F]{4}):([0-9a-fA-F]{4})", text)
    if not match:
        raise ValueError(f"GPU selector must look like 1002:7590, got {text!r}")
    return int(match[1], 16), int(match[2], 16)


def read_display_adapters():
    """Display adapters from the Windows driver registry. Read-only."""
    import winreg

    adapters = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DISPLAY_CLASS) as root:
        for index in range(winreg.QueryInfoKey(root)[0]):
            name = winreg.EnumKey(root, index)
            if not name.isdigit():
                continue
            try:
                with winreg.OpenKey(root, name) as key:
                    def value(item):
                        try:
                            return winreg.QueryValueEx(key, item)[0]
                        except FileNotFoundError:
                            return None

                    ids = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", str(value("MatchingDeviceId")), re.IGNORECASE)
                    adapters.append({
                        "name": value("DriverDesc"), "driver_version": value("DriverVersion"),
                        "vendor_software_version": value("RadeonSoftwareVersion"),
                        "dedicated_bytes": value("HardwareInformation.qwMemorySize"),
                        "vendor_id": int(ids[1], 16) if ids else None, "device_id": int(ids[2], 16) if ids else None,
                    })
            except PermissionError:
                continue
    return adapters


def run_probe(selector, path=PROBE_PATH, timeout=20):
    """One reading from the native probe. This touches the GPU driver, so callers must
    already hold the owner's authorization. Returns (json or None, reason)."""
    if not Path(path).is_file():
        return None, "native probe is not built"
    command = [str(path), "--live", "--once"]
    if selector:
        command += ["--select", selector]
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        data = json.loads(done.stdout)
    except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError) as error:
        return None, f"native probe failed: {type(error).__name__}"
    return (data, None) if data.get("status") == "ok" else (None, f"native probe: {data.get('error')}")


def pick_adapter(adapters, wanted):
    """Return (adapter, problem). Never falls back to a different GPU."""
    real = [a for a in adapters if a["vendor_id"] is not None]
    if wanted:
        real = [a for a in real if (a["vendor_id"], a["device_id"]) == wanted]
    if len(real) == 1:
        return real[0], None
    if not real:
        return None, missing("no adapter matches" if wanted else "no display adapter with PCI IDs found")
    return None, missing(f"{len(real)} adapters match; set a GPU selector", "ambiguous")


def vulkan_section(probe, reason, wanted):
    names = ("loader_api_version", "device_api_version", "driver_version_raw", "driver_name", "driver_info",
             "device_uuid", "adapter_luid", "heaps", "memory_budget_extension")
    if probe is None:
        return {name: missing(reason) for name in names}
    device = probe["device"]
    if wanted and (device["vendor_id"], device["device_id"]) != wanted:
        return {name: missing("probe reported a different GPU", "mismatch") for name in names}
    values = {**device, "loader_api_version": probe.get("loader_api_version")}
    return {name: field(values.get(name), "vulkan probe") for name in names}


def collect(hashes=None, selector=None, adapters=read_display_adapters, probe=None):
    """Fingerprint of this machine. `hashes` maps a label to a verified SHA-256.

    The Vulkan section stays "unavailable" unless the caller passes `probe=run_probe`, so
    that a live GPU query never happens by default."""
    wanted = parse_selector(selector)
    source = "Windows display driver registry"
    try:
        gpu, problem = pick_adapter(adapters(), wanted)
    except (OSError, ImportError) as error:
        gpu, problem = None, missing(f"registry unavailable: {type(error).__name__}")
    names = {"name": "name", "vendor_id": "vendor_id", "device_id": "device_id",
             "windows_driver_version": "driver_version", "vendor_software_version": "vendor_software_version",
             "physical_dedicated_bytes": "dedicated_bytes"}
    section = {new: field(gpu[old], source) if gpu else dict(problem) for new, old in names.items()}
    # The probe must answer for the same GPU, also when the registry had a single candidate.
    chosen = (gpu["vendor_id"], gpu["device_id"]) if gpu else wanted
    if probe is None:
        data, reason = None, "live Vulkan query not requested"
    elif chosen:
        data, reason = probe("%04x:%04x" % chosen)
    else:
        data, reason = None, "no unambiguous GPU to query"
    return {
        "collector_version": COLLECTOR_VERSION,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "os": known(platform.platform(), "platform module"),
        "gpu": section,
        "vulkan": vulkan_section(data, reason, chosen),
        "files_sha256": {k: field(v, "file hash") for k, v in (hashes or {}).items()},
        "note": "windows_driver_version and driver_version_raw are different numbering schemes. "
                "adapter_luid changes at every restart; device_uuid identifies the device.",
    }


def load_manifest(path):
    """Read any manifest version without changing the file."""
    data = json.loads(Path(path).read_text("utf-8"))
    version = data.setdefault("schema_version", 1)
    if not isinstance(version, int) or not 1 <= version <= MANIFEST_SCHEMA_VERSION:
        raise ValueError(f"unsupported manifest schema version {version!r}")
    if version == 1:
        data.setdefault("environment", None)  # was never recorded; do not invent it
    elif not isinstance(data.get("environment"), dict):
        raise ValueError("schema version 2 requires an environment section")
    return data
