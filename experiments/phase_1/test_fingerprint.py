"""Manifest and sampler tests. Mocked devices only; no GPU query.

Run from this directory: python -m unittest -v test_fingerprint
"""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import fingerprint
import harness

CARD = {"name": "Mock GPU", "driver_version": "1.2.3.4", "vendor_software_version": None,
        "dedicated_bytes": 8 << 30, "vendor_id": 0x1002, "device_id": 0x7590}
OTHER = {**CARD, "name": "Second GPU", "device_id": 0x7480}
PROBE = {"status": "ok", "loader_api_version": "1.4.300", "device": {
    "vendor_id": 0x1002, "device_id": 0x7590, "device_api_version": "1.4.299", "driver_version_raw": 8388999,
    "driver_name": "mock", "driver_info": "x", "device_uuid": "00", "adapter_luid": "0x0_0x1",
    "heaps": [{"index": 0, "size_bytes": 1, "flags": 1}], "memory_budget_extension": True}}


def collect(cards=(CARD,), probe=lambda s: (PROBE, None), selector=None):
    return fingerprint.collect({"server": "ab"}, selector, adapters=lambda: list(cards), probe=probe)


class FingerprintTests(unittest.TestCase):
    def test_all_fields_carry_status_and_source(self):
        env = collect()
        self.assertEqual(env["gpu"]["windows_driver_version"]["value"], "1.2.3.4")
        self.assertEqual(env["vulkan"]["driver_version_raw"]["value"], 8388999)
        self.assertNotEqual(env["vulkan"]["loader_api_version"]["value"], env["vulkan"]["device_api_version"]["value"])
        self.assertTrue(env["collected_at"].endswith("+00:00"))
        for item in (*env["gpu"].values(), *env["vulkan"].values(), *env["files_sha256"].values()):
            self.assertTrue(item["source"] if item["status"] == "ok" else item["reason"])

    def test_registry_reader(self):
        """Fake winreg: a card, an adapter without PCI IDs, a protected key and a non-adapter key."""
        keys = {"0000": {"DriverDesc": "Mock GPU", "MatchingDeviceId": r"PCI\VEN_1002&DEV_7590&REV_C0", "DriverVersion": "1.2",
                         "HardwareInformation.qwMemorySize": 5}, "0001": {"DriverDesc": "Virtual display"}, "0002": None, "Properties": {}}
        reg = mock.MagicMock(HKEY_LOCAL_MACHINE="HKLM")

        def open_key(root, name):
            if name in keys and keys[name] is None:
                raise PermissionError
            handle = mock.MagicMock()
            handle.__enter__.return_value = name
            return handle

        reg.OpenKey, reg.QueryInfoKey = open_key, lambda root: (len(keys), 0, 0)
        reg.EnumKey = lambda root, i: list(keys)[i]

        def query(key, item):
            if item not in keys[key]:
                raise FileNotFoundError
            return keys[key][item], 1

        reg.QueryValueEx = query
        with mock.patch.dict("sys.modules", winreg=reg):
            card, virtual = fingerprint.read_display_adapters()
        self.assertEqual((card["vendor_id"], card["device_id"], card["dedicated_bytes"]), (0x1002, 0x7590, 5))
        self.assertIsNone(card["vendor_software_version"])
        self.assertIsNone(virtual["vendor_id"])

    def test_missing_driver_value_is_explicit(self):
        item = collect([{**CARD, "driver_version": None}])["gpu"]["windows_driver_version"]
        self.assertEqual((item["status"], item["value"]), ("unavailable", None))

    def test_unreadable_registry_does_not_fail_the_run(self):
        env = fingerprint.collect(adapters=mock.Mock(side_effect=OSError("x")))
        self.assertEqual({v["status"] for v in env["gpu"].values()}, {"unavailable"})

    def test_missing_vulkan_data_and_no_query_by_default(self):
        self.assertIn("not built", collect(probe=lambda s: (None, "native probe is not built"))["vulkan"]["heaps"]["reason"])
        with mock.patch.object(fingerprint.subprocess, "run") as started:
            env = fingerprint.collect(adapters=lambda: [CARD])
        started.assert_not_called()
        self.assertIn("not requested", env["vulkan"]["heaps"]["reason"])

    def test_two_adapters_are_ambiguous_until_selected(self):
        asked = mock.Mock()
        env = collect([CARD, OTHER], probe=asked)
        self.assertEqual(env["gpu"]["name"]["status"], "ambiguous")
        asked.assert_not_called()
        self.assertEqual(collect([CARD, OTHER], selector="1002:7590")["gpu"]["name"]["value"], "Mock GPU")
        self.assertEqual(collect(selector="10de:0001")["gpu"]["name"]["status"], "unavailable", "never substitute another GPU")

    def test_probe_answer_from_another_gpu_is_a_mismatch(self):
        other = {**PROBE, "device": {**PROBE["device"], "device_id": 1}}
        self.assertEqual({v["status"] for v in collect(probe=lambda s: (other, None))["vulkan"].values()}, {"mismatch"})

    def test_probe_failures_give_a_reason(self):
        with tempfile.TemporaryDirectory() as root:
            exe = Path(root) / "p.exe"
            self.assertIn("not built", fingerprint.run_probe(None, exe)[1])
            exe.touch()
            for result in (mock.Mock(stdout="garbage"), mock.Mock(stdout='{"status":"error","error":"no"}'), subprocess.TimeoutExpired("p", 1)):
                with mock.patch.object(fingerprint.subprocess, "run", side_effect=[result]):
                    data, reason = fingerprint.run_probe(None, exe)
                self.assertIsNone(data)
                self.assertTrue(reason)


class SchemaTests(unittest.TestCase):
    def load(self, data):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "manifest.json"
            path.write_text(json.dumps(data), "utf-8")
            before = path.read_bytes()
            result = fingerprint.load_manifest(path)
            self.assertEqual(path.read_bytes(), before)
            return result

    def test_versions(self):
        old = self.load({"experiment_id": "x"})
        self.assertEqual((old["schema_version"], old["environment"]), (1, None))
        self.assertEqual(self.load({"schema_version": 2, "environment": {}})["schema_version"], 2)
        for bad in ({"schema_version": 3}, {"schema_version": "2"}, {"schema_version": 2}):
            with self.assertRaises(ValueError):
                self.load(bad)

    def test_historical_manifests_still_load(self):
        paths = list(harness.HERE.parent.glob("phase_1*/manifests/*.json"))
        self.assertTrue(paths)
        for path in paths:
            self.assertEqual(fingerprint.load_manifest(path)["schema_version"], 1, path)

    def test_run_writes_schema_2_with_environment(self):
        cfg = json.loads((harness.HERE / "configurations" / "pilot.json").read_text("utf-8"))
        with tempfile.TemporaryDirectory() as root, mock.patch.object(harness, "verify_files"), \
                mock.patch.object(harness, "Session"), mock.patch.object(harness.socket, "socket") as sock, \
                mock.patch.object(harness.fingerprint, "collect", return_value={"mock": True}), mock.patch("builtins.print"):
            sock.return_value.__enter__.return_value.connect_ex.return_value = 1
            self.assertEqual(harness.run(cfg, False, Path(root)), 0)
            data = fingerprint.load_manifest(next(Path(root).glob("raw/*/manifest.json")))
        self.assertEqual((data["schema_version"], data["environment"]), (2, {"mock": True}))


class SamplerTests(unittest.TestCase):
    """Runs the real PowerShell text with a fake Get-Counter and stops after one sample."""

    def sample(self, counters):
        rows = ",".join(f"[pscustomobject]@{{Path='{p}';InstanceName='{i}';CookedValue={v}}}" for p, i, v in counters)
        fake = f"function Get-Counter {{ [pscustomobject]@{{CounterSamples=@({rows})}} }}\nfunction Start-Sleep {{ exit }}\n"
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", fake + harness.SAMPLER.replace("__PID__", "42")],
                             capture_output=True, text=True, timeout=60).stdout
        return json.loads(out)

    def test_adapters_are_separate_and_shared_use_does_not_leak_into_dedicated(self):
        path = r"\\pc\gpu {} memory({})\{} usage"
        a, b, p = "luid_0x00000000_0x0000abcd_phys_0", "luid_0x00000000_0x00000001_phys_0", "pid_42_luid_0x0_0x1_phys_0"
        got = self.sample([(path.format("adapter", a, "dedicated"), a, 1000), (path.format("adapter", a, "shared"), a, 9000),
                           (path.format("adapter", b, "dedicated"), b, 0),
                           (path.format("process", p, "dedicated"), p, 70), (path.format("process", p, "shared"), p, 5)])
        self.assertEqual(got["adapters"], {a: {"dedicated": 1000, "shared": 9000}, b: {"dedicated": 0, "shared": None}})
        self.assertEqual((got["vram_total"], got["vram_process"], got["shared_process"]), (1000, 70, 5))

    def test_no_counters_is_null(self):
        got = self.sample([])
        self.assertEqual((got["vram_total"], got["adapters"]), (None, {}))


if __name__ == "__main__":
    unittest.main()
