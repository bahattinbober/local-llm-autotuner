"""Offline tests. Simulated machine or --dry-run helper only; no GPU query or allocation.

Run from this directory: python -m unittest -v
"""

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest import mock

import live
import responsiveness as rsp
import vramguard
from experiment import Experiment, validate
from simulate import LUID, SimulatedMachine
from telemetry import GIB, MIB, mib, read_counters, read_probe, reading, time_spread, value

HERE = Path(__file__).resolve().parent
CONFIG = json.loads((HERE / "configurations" / "part_a.json").read_text("utf-8"))
BUILD = HERE / "build"
built = unittest.skipUnless(os.environ.get("VRAMGUARD_NATIVE_TESTS") == "1" and (BUILD / "selftest.exe").exists(),
                            "BLOCKED: native helpers are not verified (D-034); needs VRAMGUARD_NATIVE_TESTS=1")


def simulate(**scenario):
    machine, rows = SimulatedMachine(scenario), []
    reason = Experiment(CONFIG, machine, rows.append).run()
    return machine, rows, reason


def analyzed(series="persistent_budget", **scenario):
    _, rows, reason = simulate(**scenario)
    assert reason is None, reason
    return rsp.analyze([r for r in rows if "phase" in r], series, CONFIG["repetitions"])


class TelemetryTests(unittest.TestCase):
    def sample(self, **adapters):
        return {"time": 5.0, "vram_process": 0, "adapters": adapters}

    def probe(self, heaps, budget, luid=LUID):
        return {"status": "ok", "time_unix_ms": 5000, "dxgi": None, "budget": budget, "device": {"adapter_luid": luid, "heaps": heaps}}

    def test_valid_zero_differs_from_missing_and_invalid(self):
        zero = reading("adapter_dedicated_usage_bytes", 0, 1.0)
        self.assertEqual((zero.value, zero.problem), (0, None))
        for bad in (None, -1, 1.5, "7", True):
            item = reading("adapter_dedicated_usage_bytes", bad, 1.0)
            self.assertIsNone(item.value)
            self.assertTrue(item.problem)

    def test_units_and_metadata(self):
        self.assertEqual(mib(8539602944), "8144 MiB")  # 8540 would be decimal MB
        self.assertEqual(mib(None), "unavailable")
        item = reading("vulkan_heap_budget_bytes", 1, 1.0, "p").to_json()
        self.assertEqual((item["unit"], item["scope"]), ("bytes", "os_budget"))

    def test_only_the_selected_adapter_is_read(self):
        both = {f"luid_{LUID}_phys_0": {"dedicated": 7, "shared": None}, "luid_0x00000000_0x00000001_phys_0": {"dedicated": 99, "shared": 1}}
        got = read_counters(self.sample(**both), LUID, "holder")
        self.assertEqual(value(got, "adapter_dedicated_usage_bytes"), 7)
        self.assertIsNone(value(got, "adapter_shared_usage_bytes"))
        self.assertEqual(value(got, "process_dedicated_usage_bytes"), 0)
        self.assertIsNone(value(read_counters(self.sample(**both), "0x00000000_0x00000002", "h"), "adapter_dedicated_usage_bytes"))

    def test_two_counter_entries_for_one_adapter_are_not_guessed(self):
        both = {f"luid_{LUID}_phys_{n}": {"dedicated": 7, "shared": 1} for n in (0, 1)}
        got = read_counters(self.sample(**both), LUID, "holder")
        self.assertIsNone(value(got, "adapter_dedicated_usage_bytes"))
        self.assertIn("2 counter instances", got[0].problem)

    def test_several_heaps_stay_separate(self):
        heaps = [{"index": 0, "size_bytes": 8 * GIB, "device_local": True}, {"index": 1, "size_bytes": GIB, "device_local": False},
                 {"index": 2, "size_bytes": GIB, "device_local": True}]
        budget = [{"index": 0, "budget_bytes": 9 * GIB, "usage_bytes": GIB}, {"index": 1, "budget_bytes": 5, "usage_bytes": 0},
                  {"index": 2, "budget_bytes": GIB, "usage_bytes": 2 * GIB}]
        got = read_probe(self.probe(heaps, budget), LUID, "p")
        self.assertEqual([r.detail for r in got if r.name == "vulkan_heap_budget_bytes"], ["heap 0", "heap 2"])
        self.assertIsNone(value(got, "vulkan_heap_budget_bytes"), "two heaps must not be merged silently")
        self.assertEqual(value(got, "engine_formula_free_bytes"), 7 * GIB)  # clamped to heap size; heap 2 adds 0

    def test_unsupported_extension_and_wrong_adapter(self):
        heaps = [{"index": 0, "size_bytes": GIB, "device_local": True}]
        for data, word in ((self.probe(heaps, None), "not supported"), (self.probe(heaps, None, "0x1_0x2"), "expected"), (None, "no answer")):
            got = read_probe(data, LUID, "p")
            self.assertIsNone(value(got, "engine_formula_free_bytes"))
            self.assertIn(word, next(r.problem for r in got if r.name == "vulkan_heap_budget_bytes"))

    def test_inconsistent_timestamps_are_not_used(self):
        self.assertEqual(time_spread([reading("adapter_dedicated_usage_bytes", 1, t) for t in (1.0, 6.0)]), 5.0)
        machine = SimulatedMachine({})
        original = machine.probe_json
        machine.probe_json = lambda: {**original(), "time_unix_ms": 1}
        rows = []
        Experiment(CONFIG, machine, rows.append).run()
        late = [r for r in rows if r.get("phase") == "up"]
        self.assertTrue(late)
        self.assertTrue(all(r["persistent_budget"] is None and not r["time_consistent"] for r in late))


class AnalysisTests(unittest.TestCase):
    def largest(self, result):
        return [round(c["largest"]["responsiveness"], 2) for c in result["cycles"]]

    def test_constant_budget(self):
        result = analyzed(response=0)
        self.assertEqual(self.largest(result), [0, 0, 0])
        self.assertTrue(result["registered_outcome"].startswith("not responsive"))
        self.assertEqual(result["guarded_outcome"], "NOT RESPONSIVE IN THE TESTED RANGE")

    def test_full_and_partial_response_for_every_source(self):
        for series in ("persistent_budget", "fresh_budget", "persistent_engine_free", "fresh_engine_free"):
            self.assertEqual(self.largest(analyzed(series, response=1)), [1, 1, 1], series)
        partial = analyzed(response=0.5)
        self.assertEqual((self.largest(partial), partial["guarded_outcome"]), ([0.5] * 3, "PARTIAL"))

    def test_a_gap_of_zero_seconds_is_consistent(self):
        _, rows, _ = simulate()
        self.assertTrue(all(r["time_consistent"] for r in rows if "phase" in r))
        self.assertEqual(analyzed("fresh_budget")["cycles"][0]["warnings"], [], "a series sampled less often has no missing data")

    def test_ratio_is_not_a_correlation(self):
        self.assertEqual(self.largest(analyzed(response=0.01)), [0.01] * 3)  # correlation would be -1

    def test_delay_is_measured_and_slow_change_is_not_accepted(self):
        points = analyzed(response=1, lag_s=4)["cycles"][0]["points"]
        self.assertGreaterEqual(points[0]["reaction_s"], 4)
        self.assertTrue(points[0]["valid"])
        self.assertLess(analyzed(response=1)["cycles"][0]["points"][0]["reaction_s"], 4)
        slow = analyzed(response=1, lag_s=14)["cycles"][0]["points"]
        self.assertIn("values were still moving", [p["reason"] for p in slow])

    def test_threshold_response_is_called_nonlinear(self):
        result = analyzed(response=1, threshold=2048)
        self.assertTrue(result["cycles"][0]["nonlinear"])
        self.assertEqual(result["guarded_outcome"], "NONLINEAR")
        result["cycles"][0]["nonlinear"] = False
        self.assertTrue(rsp.guarded_outcome(result["cycles"], 3).startswith("INCONCLUSIVE"))
        self.assertFalse(analyzed(response=0.5)["cycles"][0]["nonlinear"])

    def test_release_is_reported_separately(self):
        cycle = analyzed(response=1, release_response=0.25)["cycles"][0]
        self.assertAlmostEqual(cycle["largest"]["responsiveness"], 1)
        self.assertEqual([round(r["responsiveness"], 2) for r in cycle["release"]], [0.25] * 5)

    def test_noise_widens_uncertainty(self):
        clean, noisy = analyzed(response=1), analyzed(response=1, noise=10)
        self.assertGreater(noisy["cycles"][0]["largest"]["uncertainty"], clean["cycles"][0]["largest"]["uncertainty"])
        self.assertAlmostEqual(noisy["cycles"][0]["largest"]["responsiveness"], 1, delta=0.05)

    def test_zero_or_small_rise_gives_no_ratio(self):
        self.assertIsNone(rsp.ratio(0, 0, 0)[0])
        self.assertIsNone(rsp.ratio(100 * MIB, 255 * MIB, 0)[0])
        self.assertIsNone(rsp.ratio(100 * MIB, 300 * MIB, 100 * MIB)[0], "noise could explain the rise")
        self.assertEqual(rsp.ratio(-256 * MIB, 256 * MIB, 0)[0], -1)

    def test_missing_readings_are_not_zero(self):
        _, rows, reason = simulate(events=[[0, "no_budget", True]])
        self.assertIn("not supported", reason)
        self.assertIsNone(rows[0]["persistent_budget"])
        result = rsp.analyze(rows, "persistent_budget", CONFIG["repetitions"])
        self.assertTrue(result["registered_outcome"].startswith("no result"))
        self.assertTrue(result["guarded_outcome"].startswith("INCONCLUSIVE"))

    def test_memory_that_the_counter_does_not_show_is_invalid(self):
        level = lambda phase, req, ext: {"phase": phase, "requested": req, "external": ext, "reported": GIB, "settled": True,
                                         "reaction_s": 0, "missing": 0, "spread": {"external": 0, "reported": 0}}
        point = rsp.analyze_cycle([level("baseline", 0, GIB), level("up", GIB, GIB + 300 * MIB)])["points"][0]
        self.assertFalse(point["valid"])
        self.assertIn("does not show", point["reason"])

    def test_outcomes_at_the_edges(self):
        def cycles(*values, error=0.0):
            return [{"largest": {"responsiveness": v, "uncertainty": error, "requested": GIB}, "nonlinear": False} for v in values]

        self.assertTrue(rsp.registered_outcome(cycles(0.1, 0.9, 0.9)).startswith("not defined"))
        self.assertTrue(rsp.registered_outcome(cycles(-1, -1, -1)).startswith("not responsive"), "literal rule, kept on purpose")
        self.assertTrue(rsp.guarded_outcome(cycles(-1, -1, -1), 3).startswith("ANOMALOUS"))
        self.assertTrue(rsp.guarded_outcome(cycles(0.19, 0.19, 0.19, error=0.05), 3).startswith("INCONCLUSIVE"))
        self.assertTrue(rsp.guarded_outcome(cycles(0, 0), 3).startswith("INCONCLUSIVE"))


class SafetyTests(unittest.TestCase):
    def test_limits_cannot_be_raised(self):
        validate(CONFIG)
        for change in ({"total_limit_mib": 6500}, {"min_free_ram_mib": 1024}, {"increment_mib": 512}, {"steps_mib": [8192]},
                       {"steps_mib": [1024, 512]}, {"holder_lifetime_s": 3600}, {"run_limit_s": 0}):
            with self.assertRaises(ValueError, msg=str(change)):
                validate({**CONFIG, **change})

    def test_steps_stop_at_the_ceiling(self):
        machine, rows, reason = simulate(external=3000)
        self.assertIsNone(reason)
        self.assertTrue(any("not attempted" in r.get("note", "") for r in rows))
        self.assertLessEqual(max(r["external"] for r in rows if "phase" in r), CONFIG["total_limit_mib"] * MIB)
        self.assertEqual(machine.held, 0)

    def stopped(self, word, grows=None, **scenario):
        machine, _, reason = simulate(**scenario)
        self.assertIn(word, reason or "")
        self.assertEqual((machine.held, machine.open_holders), (0, 0), "memory must be released")
        if grows is not None:
            self.assertEqual(machine.grow_calls, grows)

    def test_every_problem_stops_and_releases(self):
        self.stopped("hard limit", grows=0, external=6700)
        self.stopped("telemetry unavailable", grows=0, events=[[0, "no_telemetry", True]])
        self.stopped("telemetry unavailable", events=[[40, "no_telemetry", True]])
        self.stopped("free RAM", events=[[40, "free_ram_gib", 1.5]])
        self.stopped("hard limit", events=[[60, "external", 6600]])
        self.stopped("no valid answer", grows=1, events=[[0, "holder_dies", True]])  # one attempt, no retry

    def test_probe_failure_or_another_adapter_stops(self):
        self.stopped("persistent probe", events=[[60, "no_budget", True]])
        for answer, word in ((None, "no answer"), ({"device": {"adapter_luid": "0x1_0x2"}}, "expected")):
            machine, rows = SimulatedMachine({}), []
            good = machine.fresh_probe
            machine.fresh_probe = lambda: answer and {**good(), **answer}
            reason = Experiment(CONFIG, machine, rows.append).run()
            self.assertIn("fresh probe", reason)
            self.assertIn(word, reason)
            self.assertEqual((machine.held, len(rows)), (0, 4), "the failing snapshot is kept")

    def test_watchdog_reason_is_reported(self):
        self.stopped("watchdog: shared", events=[[50, "watchdog", "shared memory"]])

    def test_heartbeat_survives_the_slowest_allowed_calls(self):
        machine, last = SimulatedMachine({}), []
        opened = machine.holder

        def slow(call):
            def wrapped(*args):
                machine.time += 7.9  # every timeout in live.py is 8 s
                return call(*args)
            return wrapped

        machine.fresh_sample, machine.fresh_probe = slow(machine.fresh_sample), slow(machine.fresh_probe)

        @contextmanager
        def watched():
            with opened() as holder:
                for name in ("ping", "grow", "shrink"):
                    def timed(*args, call=getattr(holder, name)):
                        last.append(machine.time)
                        return call(*args)
                    setattr(holder, name, timed)
                yield holder

        machine.holder = watched
        cfg = {**CONFIG, "repetitions": 1, "run_limit_s": 1800, "steps_mib": [256]}
        self.assertIsNone(Experiment(cfg, machine, lambda row: None).run())
        self.assertLess(max(b - a for a, b in zip(last, last[1:])), 15)

    def test_run_time_limit(self):
        machine, rows = SimulatedMachine({}), []
        self.assertIn("time limit", Experiment({**CONFIG, "run_limit_s": 30}, machine, rows.append).run())
        self.assertEqual(machine.held, 0)

    def test_run_without_authorization_starts_nothing(self):
        for phrase in ("", "yes"):
            with mock.patch.object(vramguard, "run_live") as started, mock.patch("builtins.print"):
                self.assertEqual(vramguard.main(["run", "--authorize", phrase]), 2)
            started.assert_not_called()


class FakeMonitor:
    def __init__(self, process, limits, assign, deadline):
        self.violation, self.limits = None, limits

    @property
    def samples(self):
        return [{"time": time.time() + 1.3, "free_ram_gib": 8.0, "vram_process": 0, "adapters": {f"luid_{LUID}_phys_0": {"dedicated": GIB, "shared": 0}}}]

    def close(self): pass


@built
class ProcessTests(unittest.TestCase):
    """Real pipes and real helper process in --dry-run mode."""

    def machine(self, monitor=FakeMonitor, **changes):
        fake = json.loads(subprocess.run([str(BUILD / "selftest.exe"), "--emit-probe"], capture_output=True, text=True, check=True).stdout)
        script = f"import sys,json,time\nd={fake!r}\nfor _ in sys.stdin:\n d['time_unix_ms']=int(time.time()*1000); print(json.dumps(d),flush=True)"
        machine = live.LiveMachine({**CONFIG, **changes}, holder_mode=["--dry-run"], probe_command=[sys.executable, "-c", script], monitor=monitor)
        machine.luid = LUID
        return machine

    def test_native_self_test(self):
        done = subprocess.run([str(BUILD / "selftest.exe")], capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)

    def test_native_json_is_understood(self):
        with self.machine().persistent_probe() as probe:
            got = read_probe(probe.read(), LUID, "p")
        self.assertEqual(value(got, "engine_formula_free_bytes"), 7 * GIB - 5 * MIB)
        self.assertIsNone(value(got, "dxgi_local_budget_bytes"))

    def test_holder_protocol_and_cleanup(self):
        with self.machine().holder() as holder:
            self.assertEqual(holder.grow(256 * MIB, GIB)["requested_bytes_held"], 256 * MIB)
            self.assertEqual(holder.shrink(256 * MIB)["requested_bytes_held"], 0)
            answer = holder.grow(256 * MIB, 6 * GIB)
            self.assertEqual((answer["status"], answer["reason"]), ("stopped", "total dedicated memory limit"))
            holder.process.wait(5)
            self.assertIsNone(holder.ping())
        with self.assertRaises(KeyError):
            with self.machine().holder() as holder:
                raise KeyError
        self.assertIsNotNone(holder.process.poll(), "holder must not outlive an error")

    def test_whole_sequence_over_real_pipes(self):
        cfg = {**CONFIG, "steps_mib": [256, 512], "repetitions": 1, "readings_per_level": 4, "reading_interval_s": 0.01}
        machine, rows = self.machine(**cfg), []
        with machine.persistent_probe() as spare:
            machine.fresh_probe = spare.read
            self.assertIsNone(Experiment(cfg, machine, rows.append).run())
        phases = [(r["phase"], r["requested"] // MIB) for r in rows]
        self.assertEqual(list(dict.fromkeys(phases)), [("baseline", 0), ("up", 256), ("up", 512), ("down", 256), ("recovery", 0)])
        self.assertTrue(all(r["time_consistent"] and r["persistent_budget"] == 7 * GIB for r in rows))

    def test_live_entry_point_wiring(self):
        first = json.loads(subprocess.run([str(BUILD / "selftest.exe"), "--emit-probe"], capture_output=True, text=True, check=True).stdout)
        with mock.patch.object(live.LiveMachine, "fresh_probe", return_value=first), mock.patch.object(vramguard, "execute", return_value=0) as execute, \
                mock.patch.object(live.fingerprint, "collect", return_value={}) as collect:
            self.assertEqual(vramguard.run_live(CONFIG), 0)
        self.assertEqual(execute.call_args.args[1].luid, LUID)
        self.assertFalse(execute.call_args.args[3], "a live run is not synthetic")
        self.assertEqual(set(collect.call_args.args[0]), {"vg_probe.exe", "vg_hold.exe"})
        with mock.patch.object(live.LiveMachine, "fresh_probe", return_value=None), mock.patch("builtins.print"):
            self.assertEqual(vramguard.run_live(CONFIG), 1)

    def test_holder_ends_by_itself(self):
        base = [str(BUILD / "vg_hold.exe"), "--dry-run"]
        started = time.monotonic()
        process = subprocess.Popen([*base, "--lifetime-s", "1"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL)
        self.assertEqual(process.wait(10), 3)
        process.stdin.close()
        self.assertLess(time.monotonic() - started, 5)
        self.assertEqual(subprocess.run(base, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=10).returncode, 0, "closed stdin ends it")

    def test_helpers_refuse_without_live_flag(self):
        for name in ("vg_probe.exe", "vg_hold.exe"):
            done = subprocess.run([str(BUILD / name)], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=10)
            self.assertEqual(done.returncode, 2)
            self.assertIn("refused", done.stdout)

    def test_watchdog_stops_the_holder(self):
        """The real Phase 1 monitor with a scripted sampler that reports 7 GiB."""
        over = "while ($true) { '{\"vram_total\": %d}'; Start-Sleep -Milliseconds 200 }" % (7 * GIB)
        with mock.patch.object(live.harness, "SAMPLER", over):
            machine = self.machine(monitor=live.harness.Monitor)
            with machine.holder() as holder:
                holder.process.wait(20)
                self.assertIn("dedicated", machine.monitor.violation)
                self.assertIsNone(machine.fresh_sample())
            self.assertIsNotNone(machine.monitor._sampler.poll(), "the sampler must end too")


class ReportTests(unittest.TestCase):
    def test_dry_run_output_is_labelled_synthetic_everywhere(self):
        with tempfile.TemporaryDirectory() as root, mock.patch("builtins.print"):
            out = Path(root) / "run"
            self.assertEqual(vramguard.main(["dry-run", str(HERE / "fixtures" / "constant.json"), "--out", str(out)]), 0)
            self.assertIn("SYNTHETIC", (out / "report.md").read_text("utf-8").splitlines()[0])
            self.assertTrue(json.loads((out / "report.json").read_text("utf-8"))["synthetic"])
            self.assertTrue(json.loads((out / "manifest.json").read_text("utf-8"))["synthetic"])
            self.assertTrue(all(json.loads(x)["synthetic"] for x in (out / "rows.jsonl").read_text("utf-8").splitlines()))
            text = (out / "report.md").read_text("utf-8")
            for part in ("Scope", "os_budget", "Responsiveness", "Limitations", "not a defect"):
                self.assertIn(part, text)

    def test_unmarked_fixture_is_refused(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "x.json"
            path.write_text('{"scenario": {}}', "utf-8")
            with self.assertRaises(ValueError):
                vramguard.main(["dry-run", str(path)])

    def test_stopped_run_still_has_a_report(self):
        with tempfile.TemporaryDirectory() as root, mock.patch("builtins.print"):
            out = Path(root) / "run"
            machine = SimulatedMachine({"events": [[40, "no_telemetry", True]]})
            self.assertEqual(vramguard.execute(CONFIG, machine, out, True, {}), 1)
            self.assertIn("telemetry unavailable", (out / "report.md").read_text("utf-8"))


if __name__ == "__main__":
    unittest.main()
