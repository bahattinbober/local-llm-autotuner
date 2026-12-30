"""Tests for the pilot harness. No model and no GPU work.

Run from this directory: python -m unittest -v
"""

import copy
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import analysis
import gpu_sensors
import harness

CONFIG = json.loads((harness.HERE / "configurations" / "pilot.json").read_text("utf-8"))
CONFIGS_1B = {p.stem: json.loads(p.read_text("utf-8"))
              for p in (harness.HERE.parent / "phase_1b" / "configurations").glob("*.json")}

RECOVERY = json.loads((harness.HERE.parent / "phase_1b_recovery" / "configurations" / "recovery.json").read_text("utf-8"))

FAKE_SERVER = r'''
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
args = sys.argv[1:]
port = int(args[args.index("--port") + 1])
layers = 24 if "24" in args else 37
print(f"load_tensors: offloaded {layers}/37 layers to GPU\nllama_context: n_ctx                 = {args[args.index('--ctx-size') + 1]}", flush=True)
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def reply(self, body):
        data = json.dumps(body).encode()
        self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers()
        self.wfile.write(data)
    def do_GET(self): self.reply({"status": "ok"})
    def do_POST(self):
        q = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        n, g = len(q["prompt"]), q["n_predict"]
        if MODE == "hang" and g == 128: time.sleep(60)
        self.reply({"timings": {"cache_n": 0, "prompt_n": n, "prompt_ms": n * 1.0, "predicted_n": g, "predicted_ms": (g - 1) * 20.0}})
HTTPServer(("127.0.0.1", port), H).serve_forever()
'''


class FakeMonitor:
    """Healthy, quiet machine."""

    violation = None

    def __init__(self, server, limits, assign, deadline=None):
        self.samples = [{"time": time.time(), "free_ram_gib": 8.0, "vram_total": harness.GIB, "gpu_other_pct": 1.0}] * 3

    def check(self): pass

    def window(self, start, end): return self.samples

    def close(self): pass


def timings(**changes):
    return {"timings": {"cache_n": 0, "prompt_n": 512, "prompt_ms": 1000.0, "predicted_n": 128, "predicted_ms": 2540.0, **changes}}


class MetricTests(unittest.TestCase):
    def test_decode_rate_uses_steps_and_excludes_prefill(self):
        metrics, problems = harness.extract_metrics(timings(), 512, 128)
        self.assertEqual(problems, [])
        self.assertAlmostEqual(metrics["prefill_tps"], 512)
        self.assertAlmostEqual(metrics["decode_tps"], 50)

    def test_unpopulated_or_cached_context_is_invalid(self):
        self.assertTrue(harness.extract_metrics(timings(prompt_n=1, cache_n=511), 512, 128)[1])
        self.assertTrue(harness.extract_metrics(timings(predicted_n=5), 512, 128)[1])

    def test_disagreement_with_engine_rate_is_invalid(self):
        self.assertEqual(harness.extract_metrics(timings(predicted_per_second=50.0), 512, 128)[1], [])
        self.assertIn("differs", harness.extract_metrics(timings(predicted_per_second=50.4), 512, 128)[1][0])

    def test_missing_timing_gives_no_metrics(self):
        metrics, problems = harness.extract_metrics({"content": "text"}, 512, 128)
        self.assertIsNone(metrics)
        self.assertIn("missing timings", problems[0])


class ConfigurationTests(unittest.TestCase):
    def test_deepest_request_fits_the_fixed_capacity(self):
        for cfg in (CONFIG, *CONFIGS_1B.values(), RECOVERY):
            args = cfg["common_args"]
            capacity = int(args[args.index("--ctx-size") + 1])
            deepest = max(d for b in cfg["blocks"] for d in b["depths"])
            self.assertLessEqual(deepest + cfg["generated_tokens"], capacity)

    def test_1b_explicit_profiles_differ_only_in_microbatch(self):
        self.assertEqual(len(CONFIGS_1B), 2)
        for cfg in CONFIGS_1B.values():
            explicit = [list(p["args"]) for name, p in cfg["profiles"].items() if name != "N"]
            sizes = [args.pop(args.index("--ubatch-size") + 1) for args in explicit]
            self.assertEqual(len(set(sizes)), 3)
            self.assertTrue(all(args == explicit[0] for args in explicit))
            self.assertEqual(cfg["analysis"], {**CONFIG["analysis"], "min_blocks": 3})

    def test_1b_order_is_balanced(self):
        for cfg in CONFIGS_1B.values():
            for key in ("profiles", "depths"):
                orders = [b[key] for b in cfg["blocks"]]
                self.assertTrue(all(sorted(map(str, o)) == sorted(map(str, orders[0])) for o in orders))
                for item in orders[0]:
                    self.assertEqual(len({o.index(item) for o in orders}), 3, f"{item} repeats a position")

    def test_recovery_keeps_limits_rules_and_balance(self):
        self.assertEqual(RECOVERY["limits"]["max_vram_gib"], CONFIG["limits"]["max_vram_gib"])
        self.assertEqual(RECOVERY["analysis"], {**CONFIG["analysis"], "min_blocks": 3})
        rule = RECOVERY["admission"]
        self.assertGreaterEqual(rule["margin_gib"], 0.30)
        gate = RECOVERY["limits"]["max_vram_gib"] - rule["projected_process_gib"] - rule["margin_gib"]
        self.assertAlmostEqual(RECOVERY["limits"]["max_start_vram_gib"], gate)
        for key in ("profiles", "depths"):
            for position in range(3):
                self.assertEqual(len({b[key][position] for b in RECOVERY["blocks"]}), 3)

    def test_raising_the_memory_limit_needs_its_own_authorization(self):
        phrases = {cfg["limits"]["max_vram_gib"]: cfg["authorization"] for cfg in CONFIGS_1B.values()}
        self.assertEqual(sorted(phrases), [6.5, 7.2])
        self.assertIn("7.2", phrases[7.2])
        path = harness.HERE.parent / "phase_1b" / "configurations" / "raised-limit.json"
        argv = ["harness.py", "--config", str(path), "run", "--authorize", phrases[6.5]]
        with mock.patch.object(sys, "argv", argv), mock.patch.object(harness, "run") as run:
            self.assertEqual(harness.main(), 2)
        run.assert_not_called()

    def test_server_is_local_and_ignores_inherited_engine_settings(self):
        command = harness.server_command(CONFIG, "A")
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
        with mock.patch.dict(os.environ, {"LLAMA_ARG_CTX_SIZE": "99", "GGML_VK_VISIBLE_DEVICES": "7"}):
            env = harness.server_environment(CONFIG)
        self.assertNotIn("LLAMA_ARG_CTX_SIZE", env)
        self.assertNotIn("GGML_VK_VISIBLE_DEVICES", env)

    def test_run_without_authorization_starts_nothing(self):
        with mock.patch.object(sys, "argv", ["harness.py", "run"]), mock.patch.object(harness, "run") as run:
            self.assertEqual(harness.main(), 2)
        run.assert_not_called()

    def test_redact_removes_home_directory(self):
        self.assertNotIn(Path.home().name, harness.redact(f"open {Path.home()}\\x and {Path.home().as_posix()}/y"))


class SafetyTests(unittest.TestCase):
    def test_limits(self):
        limits, gib = CONFIG["limits"], harness.GIB
        self.assertIsNone(harness.limit_violation({"vram_total": 4 * gib, "shared_process": 0}, 6, limits))
        self.assertIn("RAM", harness.limit_violation({}, 1.0, limits))
        self.assertIn("dedicated", harness.limit_violation({"vram_total": 7 * gib}, 6, limits))
        self.assertIn("shared", harness.limit_violation({"shared_process": 3 * gib}, 6, limits))

    def test_missing_telemetry_is_none_not_zero(self):
        summary = harness.summarize_samples([{"vram_process": None, "free_ram_gib": 5.0}])
        self.assertIsNone(summary["peak_vram_process_gib"])
        self.assertIsNone(summary["mean_background_gpu_pct"])

    def idle(self, *levels, count=30):
        return [{"time": i, "vram_total": v * harness.GIB if v else None, "free_ram_gib": 9.0, "gpu_other_pct": 1.0}
                for i, v in zip(range(count), levels * count)]

    def test_admission_uses_the_highest_idle_level(self):
        judge = lambda samples: harness.assess_memory(samples, 6.5, RECOVERY["admission"])
        self.assertTrue(judge(self.idle(1.0))["admitted"])
        self.assertFalse(judge(self.idle(1.0, 1.0, 1.2))["admitted"], "a low median must not hide a peak")
        self.assertAlmostEqual(judge(self.idle(1.0, 1.2))["idle_vram_gib"]["variation"], 0.2)

    def test_missing_telemetry_is_not_admitted(self):
        for samples in ([], self.idle(None), self.idle(0.5, count=5)):
            self.assertFalse(harness.assess_memory(samples, 6.5, RECOVERY["admission"])["admitted"])

    def test_refused_admission_starts_no_server(self):
        cfg = copy.deepcopy(RECOVERY)
        cfg["admission"]["observe_s"] = 0
        with tempfile.TemporaryDirectory() as root, mock.patch.object(harness.Session, "run_profile") as started:
            with self.assertRaisesRegex(harness.StopSession, "nothing was loaded"):
                harness.Session(cfg, Path(root), monitor=FakeMonitor).execute()
            self.assertTrue((Path(root) / "assessment.json").exists())
        started.assert_not_called()

    def test_missing_gpu_sensor_library_reads_as_none(self):
        with mock.patch.object(gpu_sensors.ctypes, "WinDLL", side_effect=OSError("not found")):
            sensors = gpu_sensors.GpuSensors()
        self.assertIn("unavailable", sensors.error)
        self.assertEqual(set(sensors.read().values()), {None})

    def watch(self, sampler, **changes):
        """Run a real monitor with a scripted sampler and a dummy server."""
        server = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
        self.addCleanup(harness.stop_process, server)
        deadline = time.monotonic() + changes.pop("deadline_s", 60)
        with mock.patch.object(harness, "SAMPLER", sampler):
            monitor = harness.Monitor(server, {**CONFIG["limits"], **changes}, harness.create_kill_on_close_job(), deadline)
        self.addCleanup(monitor.close)
        for _ in range(100):
            if monitor.violation and server.poll() is not None:
                return monitor.violation
            time.sleep(0.1)
        self.fail("server was not stopped")

    def test_watchdog_acts_without_waiting_for_a_request(self):
        silent = "Start-Sleep 60"
        blind = "while ($true) { '{\"vram_total\": null}'; Start-Sleep -Milliseconds 200 }"
        self.assertIn("telemetry", self.watch(silent, telemetry_silence_s=1))
        self.assertIn("telemetry", self.watch(blind, telemetry_silence_s=2))
        self.assertIn("budget", self.watch(silent, deadline_s=1))

    def test_start_waits_for_memory_and_then_names_the_reason(self):
        class Busy(FakeMonitor):
            def __init__(self, *args):
                super().__init__(*args)
                self.samples = [{**s, "vram_total": 3 * harness.GIB} for s in self.samples]

        with tempfile.TemporaryDirectory() as root:
            cfg = copy.deepcopy(CONFIG)
            self.assertEqual(harness.Session(cfg, Path(root), monitor=FakeMonitor).wait_until_idle()["vram_total"], harness.GIB)
            cfg["limits"]["idle_wait_s"] = 2
            with self.assertRaisesRegex(harness.StopSession, "3.00 GiB of GPU memory"):
                harness.Session(cfg, Path(root), monitor=Busy).wait_until_idle()

    def test_children_die_with_the_harness(self):
        code = (
            "import subprocess, sys, os, harness\n"
            "assign = harness.create_kill_on_close_job()\n"
            "p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
            "assign(p); print(p.pid, flush=True); os._exit(1)\n"
        )
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=harness.HERE, timeout=30)
        pid = out.stdout.strip()
        self.assertTrue(pid.isdigit(), out.stderr)
        for _ in range(20):
            listing = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV"], capture_output=True, text=True).stdout
            if f'"{pid}"' not in listing:
                return
            time.sleep(0.25)
        self.fail("child process survived")


class SessionTests(unittest.TestCase):
    def run_fake(self, mode="ok", config=CONFIG, **limits):
        temp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        script = root / "fake_server.py"
        script.write_text(f"MODE = {mode!r}\n" + FAKE_SERVER, "utf-8")
        cfg = copy.deepcopy(config)
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            cfg["port"] = probe.getsockname()[1]
        cfg["limits"].update(pause_s=0, **limits)

        real_command = harness.server_command

        def command(c, name):
            return [sys.executable, str(script), *real_command(c, name)[1:]]

        with mock.patch.object(harness, "server_command", command), \
                mock.patch.object(harness.Session, "wait_until_idle", lambda s: {}), \
                mock.patch("builtins.print"):
            session, error = harness.Session(cfg, root, monitor=FakeMonitor), None
            try:
                session.execute()
            except harness.StopSession as stop:
                error = str(stop)
        rows = [json.loads(x) for x in (root / "results.jsonl").read_text("utf-8").splitlines()]
        with socket.socket() as probe:
            self.assertNotEqual(probe.connect_ex(("127.0.0.1", cfg["port"])), 0, "server left running")
        return rows, error

    def test_full_matrix_is_recorded(self):
        rows, error = self.run_fake()
        self.assertIsNone(error)
        cells = [(r["block"], r["profile"], r["depth"]) for r in rows if r["kind"] == "measured"]
        self.assertEqual(len(cells), 18)
        self.assertEqual(len(set(cells)), 18)
        self.assertTrue(all(r["valid"] for r in rows if r["kind"] == "measured"))

    def test_1b_matrix_warms_up_every_process_the_same_way(self):
        for cfg in CONFIGS_1B.values():
            rows, error = self.run_fake(config=cfg)
            self.assertIsNone(error)
            measured = {(r["block"], r["profile"], r["depth"]) for r in rows if r["kind"] == "measured" and r["valid"]}
            self.assertEqual(len(measured), 36)
            warmups = [r["depth"] for r in rows if r["kind"] == "warmup"]
            self.assertEqual(warmups, [step["depth"] for step in cfg["warmup"]] * 12)

    def test_timeout_is_recorded_and_ends_the_session(self):
        rows, error = self.run_fake("hang", request_s=1)
        self.assertIn("request failed", error)
        failed = [r for r in rows if r["kind"] == "measured"]
        self.assertEqual(len(failed), 1)
        self.assertFalse(failed[0]["valid"])
        self.assertIsNone(failed[0]["metrics"])


class AnalysisTests(unittest.TestCase):
    SETTINGS = CONFIG["analysis"]

    def rows(self, speeds, blocks=(1, 2)):
        """speeds: profile -> decode t/s at depths 512, 4096, 8192 (synthetic)."""
        return [
            {"kind": "measured", "block": b, "profile": p, "depth": d, "valid": True, "interference": False,
             "metrics": {"decode_tps": v, "prefill_tps": v, "engine_total_ms": 1000 / v}}
            for b in blocks for p, vs in speeds.items() for d, v in zip((512, 4096, 8192), vs)
        ]

    def pair(self, speeds):
        result = analysis.analyze(self.rows(speeds), self.SETTINGS)
        return result["metrics"]["decode_tps"], result["metrics"]["engine_total_ms"]

    def test_clear_flip_is_a_candidate_in_both_directions_of_better(self):
        for metric in self.pair({"A": (60, 45, 30), "B": (50, 45, 40)}):
            self.assertTrue(metric["pairs"][0]["candidate_reversal"])
            self.assertAlmostEqual(metric["regret"]["value"], 0.25)

    def test_flip_inside_the_margin_is_not_a_reversal(self):
        self.assertFalse(self.pair({"A": (52, 45, 38), "B": (50, 45, 40)})[0]["pairs"][0]["candidate_reversal"])

    def test_blocks_that_disagree_are_not_a_reversal(self):
        rows = self.rows({"A": (60, 45, 30), "B": (50, 45, 40)})
        for r in rows:
            if r["block"] == 2 and r["profile"] == "A" and r["depth"] == 8192:
                r["metrics"]["decode_tps"] = 50
        self.assertFalse(analysis.analyze(rows, self.SETTINGS)["metrics"]["decode_tps"]["pairs"][0]["candidate_reversal"])

    def test_three_block_rule(self):
        settings, speeds = {**self.SETTINGS, "min_blocks": 3}, {"A": (60, 45, 30), "B": (50, 45, 40)}
        decode = lambda blocks: analysis.analyze(blocks, settings)["metrics"]["decode_tps"]
        self.assertTrue(decode(self.rows(speeds, (1, 2, 3)))["pairs"][0]["candidate_reversal"])
        self.assertFalse(decode(self.rows(speeds))["pairs"][0]["candidate_reversal"], "a partial run cannot qualify")
        rows = self.rows(speeds, (1, 2, 3))
        next(r for r in rows if (r["block"], r["profile"], r["depth"]) == (2, "A", 4096))["metrics"]["decode_tps"] = 60
        self.assertEqual(decode(rows)["drift_exceeded"], ["A@4096"], "drift in the middle block must be seen")

    def test_linear_slowdown_is_not_a_cliff_but_a_jump_is(self):
        linear = [1000 / (20 + 0.002 * d) for d in (512, 4096, 8192)]
        jump = [linear[0], linear[1], linear[2] / 2]
        cliffs = self.pair({"A": linear, "B": jump})[0]["cliffs"]
        self.assertAlmostEqual(cliffs["A"]["ratios"][0], 1.0)
        self.assertFalse(cliffs["A"]["candidate_cliff"])
        self.assertTrue(cliffs["B"]["candidate_cliff"])

    def test_invalid_runs_are_reported_not_used(self):
        rows = self.rows({"A": (60, 45, 30), "B": (50, 45, 40)})
        rows[0].update(valid=False, metrics=None)
        result = analysis.analyze(rows, self.SETTINGS)
        self.assertEqual((result["measured"], result["valid"], len(result["invalid"])), (12, 11, 1))


if __name__ == "__main__":
    unittest.main()
