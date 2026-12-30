"""Offline tests: no model, no GPU, no native helper. Run from the repository root:

    python -m unittest discover -s tests -v
"""

import contextlib
import io
import json
import shlex
import struct
import subprocess
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest import mock

from autotuner import AutotunerError, benchmark, candidates, cli, hardware, memory, model, optimizer, results
from autotuner.candidates import Config
from autotuner.optimizer import Policy, Workload

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
QWEN4, QWEN8 = (model.load_model(str(EXAMPLES / f"qwen3-{n}.json")) for n in ("4b", "8b"))
CARD = hardware.load_hardware(EXAMPLES / "hardware-rx9060xt.json")
HISTORY = results.catalog()


def run(*args):
    """(exit code, stdout, stderr) of one command."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = cli.main([str(a) for a in args])
    return code, out.getvalue(), err.getvalue()


def dataset(speeds, blocks=(1, 2), **changes):
    """SYNTHETIC results. speeds: name -> (decode, prefill, vram MiB)."""
    data = results.Dataset("synthetic", True, "complete", "fake", "ab", "x", "1", 4096, "test")
    for i, (name, (decode, prefill, vram)) in enumerate(speeds.items()):
        data.configs[name] = Config(4096, gpu_layers=i + 1)
        data.observations[name] = [results.Observation(b, 512, 128, decode, prefill, vram, False) for b in blocks]
    return replace(data, **changes)


def pick(data, goal, **policy):
    return optimizer.recommend(data, Workload(512, 128), Policy(goal, **policy))


class ModelTests(unittest.TestCase):
    def gguf(self, tensors, meta, size=None):
        text = lambda s: struct.pack("<Q", len(s)) + s.encode()
        body = b"GGUF" + struct.pack("<IQQ", 3, len(tensors), len(meta))
        for key, value in meta.items():
            body += text(key) + (struct.pack("<I", 8) + text(value) if isinstance(value, str) else struct.pack("<II", 4, value))
        offset = 0
        for name, count in tensors:
            body += text(name) + struct.pack("<IQIQ", 1, 1, 0, offset)
            offset += count
        body += b"\0" * (-len(body) % 32)
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        path = Path(folder.name) / "m.gguf"
        path.write_bytes(body + b"\0" * (offset if size is None else size))
        return path

    META = {"general.architecture": "qwen3", "qwen3.block_count": 2, "qwen3.embedding_length": 64, "qwen3.attention.head_count": 4}

    def test_header_and_tied_output(self):
        m = model.read_gguf(self.gguf([("token_embd.weight", 320), ("blk.0.a", 64), ("blk.1.a", 96), ("output_norm.weight", 32)], self.META))
        self.assertEqual((m.layers, m.head_dim, m.kv_heads), (2, 16, 4))
        self.assertEqual((m.layer_bytes, m.output_bytes, m.token_embedding_bytes), ((64, 96), 352, 320))
        self.assertIsNone(m.sha256)

    def test_damaged_files_are_reported(self):
        whole = self.gguf([("blk.0.a", 64)], self.META)
        for data in (b"", b"GGUF", b"nope" * 20, whole.read_bytes()[:60], b"GGUF" + struct.pack("<IQQ", 3, 1 << 60, 1)):
            whole.write_bytes(data)
            with self.assertRaises(AutotunerError):
                model.load_model(str(whole))
        with self.assertRaisesRegex(AutotunerError, "incomplete"):
            model.read_gguf(self.gguf([("blk.0.a", 64), ("blk.1.a", 64)], self.META, size=10))

    def test_ollama_name_cannot_leave_the_model_folder(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("../../x", "a/b", "..", "x:../y"):
                self.assertIsNone(model.ollama_blob(name, root))
            with self.assertRaisesRegex(AutotunerError, "not found"):
                model.load_model("missing:1b", root)


class HardwareTests(unittest.TestCase):
    CARD = {"name": "X", "vendor_id": 0x1002, "driver_version": "1", "dedicated_bytes": 8 << 30}

    def test_missing_values_stay_unknown(self):
        found = hardware.detect(adapters=[self.CARD], query={})
        self.assertEqual((found.vram_mib, found.vram_used_mib, found.ram_mib, found.physical_cores), (8192, None, None, None))
        self.assertIsNone(found.vram_limit_mib, "a safety limit is never invented")

    def test_several_or_no_gpus_are_not_guessed(self):
        for cards in ([], [self.CARD, self.CARD]):
            found = hardware.detect(adapters=cards, query={"vram_used": 5})
            self.assertEqual((found.gpu, found.vram_mib, found.vram_used_mib), (None, None, None))
            self.assertIn("none was chosen", found.note)

    def test_support_levels(self):
        self.assertEqual(hardware.support(CARD)[0], "measured")
        self.assertEqual(hardware.support(replace(CARD, gpu="Other AMD"))[0], "experimental")
        for change in ({"backend": "cuda"}, {"os": "Linux"}, {"backend": "magic"}, {"vendor_id": None}):
            self.assertEqual(hardware.support(replace(CARD, **change))[0], "unsupported", change)

    def test_bad_files(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "h.json"
            for text in ("x", "{}", '{"kind":"autotuner-hardware"}', '{"kind":"autotuner-hardware","os":"w","vram_mib":-1}',
                         '{"kind":"autotuner-hardware","os":"w","vram_mib":8000,"vram_limit_mib":9000}'):
                path.write_text(text, "utf-8")
                with self.assertRaises(AutotunerError, msg=text):
                    hardware.load_hardware(path)


class CandidateTests(unittest.TestCase):
    def test_generated_candidates_are_valid_bounded_and_unique(self):
        for context in (300, 2304, 8000, 40960):
            found = candidates.generate(QWEN8, context, 8, True, True)
            self.assertLessEqual(len(found), candidates.MAX_CANDIDATES)
            self.assertEqual(len({c.id for c in found}), len(found))
            self.assertTrue(found[0].fit, "the engine default is always the first candidate")
            for c in found:
                self.assertGreaterEqual(c.context, context)
                expected = c.kv_type_v != "f16" and c.flash_attention != "on"
                self.assertEqual(bool(candidates.problems(c, QWEN8, context)), expected, c)

    def test_context_is_never_reduced(self):
        with self.assertRaisesRegex(AutotunerError, "never reduced"):
            candidates.generate(QWEN8, 50000)
        self.assertIn("below the required", candidates.problems(Config(2048), QWEN8, 4096)[0])

    def test_output_changing_options_are_opt_in(self):
        self.assertEqual({c.kv_type_k for c in candidates.generate(QWEN8, 4096)}, {"f16"})

    def test_invalid_combinations_have_reasons(self):
        base = Config(4096, 99, 2048, 512, "on")
        for change, word in (({"ubatch": 4096}, "microbatch"), ({"batch": 8192}, "batch"), ({"kv_type_v": "q8_0", "flash_attention": "auto"}, "flash"),
                             ({"kv_type_k": "q3"}, "not supported"), ({"context": 4097}, "256"), ({"threads": 0}, "positive"), ({"gpu_layers": -1}, "negative")):
            self.assertIn(word, "; ".join(candidates.problems(replace(base, **change), QWEN8, 4096)), change)

    def test_arguments_round_trip(self):
        for c in candidates.generate(QWEN8, 8192, 8, True, True):
            self.assertEqual(candidates.from_arguments(c.arguments()), c)


class MemoryTests(unittest.TestCase):
    def test_parts_match_the_engine_logs(self):
        """Compare with the buffer sizes that the engine printed in the recorded runs."""
        checked = 0
        for name, target in (("phase-1a", QWEN4), ("phase-1b", QWEN8), ("phase-1b-recovery", QWEN8), ("mvp-validation", QWEN8)):
            entry = json.loads(results.CATALOG.read_text("utf-8"))["datasets"][name]
            for line in (results.CATALOG.parent / entry["rows"]).read_text("utf-8").splitlines():
                row = json.loads(line)
                if row["kind"] != "process":
                    continue
                logged = {k.split()[0]: float(v) for place, k, v in row["engine"]["buffers"] if place == "Vulkan0"}
                config = HISTORY[name].configs[row["profile"]]
                weights, kv, compute, _ = (p.mib for p in memory.gpu_parts(config, target))
                self.assertAlmostEqual(weights, logged["model"], delta=0.02)
                self.assertAlmostEqual(kv, logged["KV"], delta=0.01)
                self.assertGreaterEqual(compute, logged["compute"] - 0.02)
                self.assertLess(compute, logged["compute"] * 1.07)
                checked += 1
        self.assertEqual(checked, 28)

    def test_estimate_covers_every_recorded_peak(self):
        for name, target in (("phase-1a", QWEN4), ("phase-1b-recovery", QWEN8), ("mvp-validation", QWEN8)):
            for profile, rows in HISTORY[name].observations.items():
                total = sum(p.mib for p in memory.gpu_parts(HISTORY[name].configs[profile], target))
                self.assertGreaterEqual(total, max(o.vram_mib for o in rows), (name, profile))

    def test_the_stopped_run_would_be_rejected(self):
        busy = replace(CARD, vram_used_mib=1036)  # external use before that start
        found = memory.assess(HISTORY["phase-1b"].configs["U512"], QWEN8, busy)
        self.assertEqual(found.status, memory.REJECTED)
        self.assertIn("GPU memory", found.reasons[0])
        self.assertEqual(memory.assess(HISTORY["phase-1b-recovery"].configs["U512"], QWEN8, CARD).status, memory.FEASIBLE)

    def test_missing_information_is_never_feasible(self):
        config = Config(2304, 99, 2048, 512, "on")
        for key in ("vram_limit_mib", "vram_used_mib", "ram_free_mib", "min_free_ram_mib"):
            found = memory.assess(config, QWEN8, replace(CARD, **{key: None}))
            self.assertEqual((found.status, found.total_mib), (memory.UNKNOWN, None), key)
        for change in ({"architecture": "qwen35"}, {"layers": None}, {"head_dim": None}):
            self.assertEqual(memory.assess(config, replace(QWEN8, **change), CARD).status, memory.UNKNOWN, change)

    def test_known_excess_is_rejected_even_if_something_is_missing(self):
        found = memory.assess(Config(32768, 99, 2048, 512, "on"), replace(QWEN8, architecture="llama"), CARD)
        self.assertEqual(found.status, memory.REJECTED)

    def test_ram_reserve(self):
        found = memory.assess(Config(2304, 99, 2048, 512, "on"), QWEN8, replace(CARD, ram_free_mib=6000))
        self.assertIn("system RAM", found.reasons[0])

    def test_measured_peak_needs_the_same_driver_and_configuration(self):
        config = HISTORY["phase-1b-recovery"].configs["U512"]
        self.assertEqual(cli.measured_peak(config, QWEN8, CARD)[1], "mvp-validation/cb1c8560", "the highest peak counts")
        self.assertIsNone(cli.measured_peak(config, QWEN8, replace(CARD, driver="other")))
        self.assertIsNone(cli.measured_peak(replace(config, ubatch=64), QWEN8, CARD))


class HistoryTests(unittest.TestCase):
    def test_counts_and_no_invented_results(self):
        self.assertEqual({n: sum(map(len, d.observations.values())) for n, d in HISTORY.items()}, {"phase-1a": 18, "phase-1b": 0, "phase-1b-recovery": 27, "mvp-validation": 10})
        self.assertEqual(pick(HISTORY["phase-1b"], "speed").status, "INSUFFICIENT_EVIDENCE")
        self.assertFalse(any(d.synthetic for d in HISTORY.values()))

    def test_different_runs_are_not_comparable(self):
        text = "; ".join(HISTORY["phase-1a"].differences(HISTORY["phase-1b-recovery"]))
        for word in ("model", "driver", "context", "method"):
            self.assertIn(word, text)
        unknown = replace(HISTORY["phase-1a"], driver=None)
        self.assertTrue(unknown.differences(unknown), "an unknown driver is not the same driver")

    def test_goals_give_different_answers_on_real_data(self):
        answers = {g: optimizer.recommend(HISTORY["phase-1a"], Workload(4096, 128), Policy(g)).chosen.name for g in optimizer.GOALS}
        self.assertEqual(answers, {"speed": "A", "balanced": "A", "low-memory": "C"})

    def test_invalid_and_disturbed_rows_are_excluded_with_reason(self):
        entry = json.loads(results.CATALOG.read_text("utf-8"))["datasets"]["phase-1a"]
        rows = [json.loads(x) for x in (results.CATALOG.parent / entry["rows"]).read_text("utf-8").splitlines()]
        measured = [r for r in rows if r["kind"] == "measured"]
        measured[0].update(valid=False, metrics=None, problems=["request failed"])
        measured[1]["interference"] = True
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "r.jsonl"
            path.write_text("\n".join(map(json.dumps, rows)), "utf-8")
            data = results.read_dataset(results.CATALOG.parent / entry["manifest"], path, "x")
        self.assertEqual(sum(map(len, data.observations.values())), 16)
        self.assertIn("request failed", data.excluded[0])
        self.assertIn("other GPU activity", data.excluded[1])


class OptimizerTests(unittest.TestCase):
    def test_dominated_configuration_is_removed(self):
        found = pick(dataset({"good": (100, 2000, 3000), "bad": (80, 1900, 3500), "small": (50, 1000, 2000)}), "speed")
        self.assertEqual({s.name: s.dominated_by for s in found.scores}, {"good": None, "bad": "good", "small": None})
        self.assertEqual(found.chosen.name, "good")

    def test_goals(self):
        data = dataset({"fast": (100, 2000, 6000), "middle": (80, 1700, 3500), "small": (30, 800, 3000)})
        self.assertEqual([pick(data, g).chosen.name for g in optimizer.GOALS], ["fast", "small", "middle"])
        self.assertEqual(pick(data, "balanced", memory_weight=0).chosen.name, "fast")
        self.assertEqual(pick(data, "balanced", memory_weight=1).chosen.name, "small")
        self.assertEqual(pick(data, "low-memory", min_decode_tps=60).chosen.name, "middle")

    def test_practically_equal_is_called_a_tie(self):
        data = dataset({"a": (100, 2000, 3000), "b": (101, 1990, 3010)})
        for goal, name in (("speed", "b"), ("low-memory", "a")):
            found = pick(data, goal)
            self.assertEqual(found.chosen.name, name)
            self.assertIn("tie-break", found.reasons[-1])
        self.assertNotIn("tie-break", pick(dataset({"a": (100, 2000, 3000), "b": (50, 1000, 2000)}), "speed").reasons[-1])

    def test_equal_speed_prefers_clearly_less_memory(self):
        self.assertEqual(pick(dataset({"a": (102, 2000, 5000), "b": (100, 1990, 3000)}), "speed").chosen.name, "b")

    def test_overlapping_measurements_do_not_dominate(self):
        data = dataset({"a": (100, 2000, 3000), "b": (80, 2000, 3000)})
        self.assertEqual(pick(data, "speed").scores[1].dominated_by, "a")
        data.observations["b"][0].decode_tps = 101  # one repetition disagrees
        self.assertIsNone(pick(data, "speed").scores[1].dominated_by)

    def test_front_is_never_empty(self):
        """Random SYNTHETIC values: dominance has no cycles and ignores no better configuration."""
        import random
        rng = random.Random(7)
        for _ in range(300):
            data = dataset({str(i): (rng.uniform(50, 100), rng.uniform(900, 2000), rng.uniform(2000, 4000)) for i in range(6)})
            for goal in optimizer.GOALS:
                found = pick(data, goal)
                self.assertIsNotNone(found.chosen)
                self.assertIsNone(found.chosen.dominated_by)

    def test_insufficient_evidence(self):
        one = dataset({"a": (100, 2000, 3000)}, blocks=(1,))
        self.assertEqual(pick(one, "speed").status, "INSUFFICIENT_EVIDENCE")
        blind = dataset({"a": (100, 2000, None)})
        self.assertIn("not measured", pick(blind, "speed").scores[0].rejected)
        data = dataset({"a": (100, 2000, 3000)})
        for workload, word in ((Workload(4000, 500), "context"), (Workload(600, 10), "depth")):
            found = optimizer.recommend(data, workload, Policy("speed"))
            self.assertIsNone(found.chosen)
            self.assertIn(word, found.reasons[0])

    def test_constraint_and_bad_policy(self):
        data = dataset({"a": (100, 2000, 3000), "b": (50, 1000, 2000)})
        found = optimizer.recommend(data, Workload(512, 128), Policy("speed"), lambda s: "too big" if s.name == "a" else None)
        self.assertEqual(found.chosen.name, "b")
        for bad in ({"goal": "magic"}, {"memory_weight": 2}, {"speed_margin": -1}):
            with self.assertRaises(AutotunerError):
                Policy(**bad)

    def test_race_saves_measurements_and_survives_failures(self):
        data = dataset({"good": (100, 2000, 3000), "bad": (60, 1500, 3500), "broken": (99, 2000, 3000)}, blocks=(1, 2, 3))
        calls = []

        def measure(names, block):
            calls.append((block, tuple(names)))
            return {n: data.observations[n][0] for n in names if n != "broken"}

        seen, dropped, used = optimizer.race(list(data.configs), measure, Workload(512), Policy(), [1, 2, 3])
        self.assertEqual((used, len(seen["good"]), len(seen["bad"])), (5, 3, 1))
        self.assertEqual(dropped["broken"], "measurement failed")
        self.assertIn("good", dropped["bad"])
        self.assertEqual(calls[1:], [(2, ("good",)), (3, ("good",))])

    def test_replay_agrees_with_all_data(self):
        for name in ("phase-1a", "phase-1b-recovery", "mvp-validation"):
            data = HISTORY[name]
            for depth in sorted({o.depth for rows in data.observations.values() for o in rows}):
                workload = Workload(depth, 128)
                for goal in optimizer.GOALS:
                    seen, dropped, used, full = benchmark.replay(data, workload, Policy(goal))
                    self.assertLessEqual(used, full)
                    short = replace(data, observations={n: r for n, r in seen.items() if n not in dropped})
                    self.assertEqual(optimizer.recommend(short, workload, Policy(goal)).chosen.name, optimizer.recommend(data, workload, Policy(goal)).chosen.name)


class FakeHarness:
    """Writes harness-shaped files. SYNTHETIC numbers; starts nothing."""

    def __init__(self, stop_in_round=None, same=False, new_driver=False):
        self.configs, self.stop, self.same, self.new_driver = [], stop_in_round, same, new_driver

    def run(self, cfg, smoke_only, output):
        self.configs.append(cfg)
        folder = Path(output) / "raw" / "run"
        folder.mkdir(parents=True)
        stopped = len(self.configs) == self.stop
        rows = [{"kind": "smoke", "block": None, "profile": "x"}]
        for i, name in enumerate(cfg["blocks"][0]["profiles"]):
            config = candidates.from_arguments([*cfg["common_args"], *cfg["profiles"][name]["args"]])
            ubatch = config.ubatch or (512 if self.same else 511)  # 511: the default differs from every candidate
            rows.append({"kind": "process", "block": 1, "profile": name, "engine": {
                "gpu_layers": 37, "n_ctx": 2304, "n_batch": 2048, "n_ubatch": ubatch, "thread_lines": ["n_threads = 8"], "flash_attn_messages": ["x: Flash Attention enabled"],
                "flash_attn_requested": {"on": "enabled", "off": "disabled"}.get(config.flash_attention, "auto"), "buffers": [["Vulkan0", "KV buffer size", "324.00"]]}})
            slow = 0.5 if "flash=off" in cfg["profiles"][name]["label"] else 1
            rows.append({"kind": "measured", "block": 1, "profile": name, "depth": cfg["blocks"][0]["depths"][0], "valid": True, "problems": [], "interference": False,
                         "metrics": {"generated_tokens": 128, "decode_tps": 60 * slow + i / 10, "prefill_tps": 2000.0 * slow},
                         "telemetry": {"peak_vram_process_gib": 5.0 / slow ** 0.1}})
        (folder / "results.jsonl").write_text("" if stopped else "".join(json.dumps(r) + "\n" for r in rows), "utf-8")
        (folder / "manifest.json").write_text(json.dumps({"config": cfg, "status": "stopped" if stopped else "complete", "stop_reason": "memory" if stopped else None,
                                                          "synthetic": True, "environment": {"gpu": {"windows_driver_version": {"value": str(self.new_driver and len(self.configs))}}}}), "utf-8")
        return int(stopped)


class LiveBridgeTests(unittest.TestCase):
    WORK = Workload(1024, 128)

    def feasible(self):
        return [(c, memory.assess(c, QWEN8, CARD)) for c in candidates.generate(QWEN8, 2304, 8)][:3] + [
            (c, memory.assess(c, QWEN8, CARD)) for c in candidates.generate(QWEN8, 2304, 8) if c.flash_attention == "off"]

    def live(self, harness, phrase=benchmark.AUTHORIZATION, **changes):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.out = Path(root.name) / "out"
        return benchmark.live(self.feasible(), QWEN8, "m.gguf", CARD, self.WORK, Policy(), self.out, phrase, harness=harness, **changes)

    def test_nothing_starts_without_the_phrase(self):
        harness = FakeHarness()
        with self.assertRaisesRegex(AutotunerError, "refused"):
            self.live(harness, "yes")
        self.assertEqual(harness.configs, [])

    def test_whole_flow_with_a_fake_harness(self):
        harness = FakeHarness()
        data, dropped, used = self.live(harness)
        self.assertEqual((len(harness.configs), used, len(dropped)), (3, 4 + 3 + 3, 1))
        self.assertTrue(data.synthetic)
        found = optimizer.recommend(results.load_results(self.out), self.WORK, Policy("speed"))
        self.assertEqual(found.status, "RECOMMENDED")
        first, second = (c["blocks"][0]["profiles"] for c in harness.configs[:2])
        self.assertEqual([n for n in reversed(first) if n in second], second, "the order is reversed in round two")

    def test_identical_effective_settings_are_measured_once(self):
        harness = FakeHarness(same=True)
        data, dropped, used = self.live(harness)
        default, explicit = (c.id for c, _ in self.feasible()[:2])
        self.assertIn(f"same settings as {default}", dropped[explicit])
        self.assertEqual(used, 4 + 2 + 2)
        self.assertIsNotNone(optimizer.recommend(data, self.WORK, Policy()).chosen)

    def test_recorded_engine_default_equals_explicit_settings(self):
        """Real log: flash attention was 'auto' and the engine enabled it."""
        rows = [json.loads(x) for x in (ROOT / "experiments" / json.loads(results.CATALOG.read_text("utf-8"))["datasets"]["phase-1a"]["rows"]).read_text("utf-8").splitlines()]
        found = {r["profile"]: benchmark.effective(r["engine"]) for r in rows if r["kind"] == "process"}
        self.assertEqual(found["A"][:6], (37, 8448, 2048, 512, True, 8))
        self.assertEqual(found["B"][4], False)
        unknown = {"thread_lines": [], "flash_attn_requested": "auto", "flash_attn_messages": [], "buffers": [], "gpu_layers": 1, "n_ctx": 1, "n_batch": 1, "n_ubatch": 1}
        self.assertIsNone(benchmark.effective(unknown), "unknown settings are never called identical")

    def test_changed_driver_and_too_many_measurements_are_refused(self):
        with self.assertRaisesRegex(AutotunerError, "driver or files changed"):
            self.live(FakeHarness(new_driver=True))
        with self.assertRaisesRegex(AutotunerError, "more than 12"):
            self.live(FakeHarness(), blocks=4)

    def test_generated_configuration_keeps_the_limits(self):
        chosen = self.feasible()
        cfg = benchmark.harness_config(chosen, QWEN8, "m.gguf", CARD, self.WORK, 600)
        limits = cfg["limits"]
        self.assertEqual((limits["max_vram_gib"], limits["min_free_ram_gib"]), (6.5, 2.0))
        self.assertAlmostEqual(limits["max_start_vram_gib"] + cfg["admission"]["projected_process_gib"] + cfg["admission"]["margin_gib"], 6.5)
        self.assertNotIn("native_probe", cfg)
        for (config, _), profile in zip(chosen, cfg["profiles"].values()):
            self.assertEqual(candidates.from_arguments([*cfg["common_args"], *profile["args"]]), config)

    def test_user_name_is_not_written_to_results(self):
        path = Path.home() / "models" / "m.gguf"
        cfg = benchmark.harness_config(self.feasible(), QWEN8, path, CARD, self.WORK, 600)
        self.assertEqual(cfg["model_path"], "%USERPROFILE%/models/m.gguf")

    def test_harness_accepts_the_generated_configuration(self):
        try:
            harness = hardware.harness_module("harness")
        except (ImportError, AttributeError) as error:
            self.skipTest(f"the harness is Windows only: {error}")
        cfg = benchmark.harness_config(self.feasible(), QWEN8, "m.gguf", CARD, self.WORK, 600)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            harness.print_plan(cfg)
        self.assertIn("4 measured requests", out.getvalue())

    def test_a_stopped_round_ends_everything(self):
        harness = FakeHarness(stop_in_round=2)
        with self.assertRaisesRegex(AutotunerError, "round 2 stopped: memory"):
            self.live(harness)
        self.assertEqual(len(harness.configs), 2, "no retry")
        self.assertTrue((self.out / "round1").exists())

    def test_time_budget_and_limits(self):
        times = iter([0, 0, 1700])
        harness = FakeHarness()
        with self.assertRaisesRegex(AutotunerError, "time budget"):
            self.live(harness, clock=lambda: next(times))
        self.assertEqual(len(harness.configs), 1)
        with self.assertRaises(AutotunerError):
            self.live(FakeHarness(), max_minutes=500)

    def test_infeasible_or_unverifiable_input_is_refused(self):
        good = self.feasible()
        bad = [(good[0][0], memory.Assessment(memory.UNKNOWN, (), None, ("x",)))]
        for args in ((bad, QWEN8, CARD, self.WORK), (good, replace(QWEN8, sha256=None), CARD, self.WORK), (good, QWEN8, replace(CARD, vram_limit_mib=None), self.WORK),
                     (good, QWEN8, CARD, Workload(2300)), ([], QWEN8, CARD, self.WORK)):
            with self.assertRaises(AutotunerError):
                benchmark.harness_config(args[0], args[1], "m", args[2], args[3], 600)


class PublicationTests(unittest.TestCase):
    def test_sanitizer_removes_names_and_keeps_numbers(self):
        import runpy
        clean = runpy.run_path(str(ROOT / "experiments" / "sanitize.py"))["clean"]
        row = {"external_top": ["game:120", "a:b:7"], "x": [{"p": f"{Path.home()}/m"}], "v": 1.25, "n": None}
        self.assertEqual(clean(row), {"external_top": ["program:120", "program:7"], "x": [{"p": "%USERPROFILE%/m"}], "v": 1.25, "n": None})

    def test_published_data_names_no_program_or_user(self):
        import re
        files = [ROOT / "experiments" / e[k] for e in json.loads(results.CATALOG.read_text("utf-8"))["datasets"].values() for k in ("manifest", "rows")]
        for path in files:
            text = path.read_text("utf-8")
            for names in re.findall(r'"external_top": \[([^]]*)', text):
                self.assertTrue(all(n.strip().startswith('"program:') for n in names.split(",") if n.strip()), path)
            self.assertIsNone(re.search(r"[A-Za-z]:(\\\\|/)Users", text), path)

    def test_validation_result(self):
        """Frozen in D-041: practical equivalence, not an improvement."""
        found = optimizer.recommend(HISTORY["mvp-validation"], Workload(1024, 128), Policy())
        self.assertEqual(found.chosen.name, "c8bd785f")
        self.assertIn("keeping the engine default is just as good", run("recommend", "--results", "mvp-validation", "--prompt", 1024)[1])
        _, dropped, used, full = benchmark.replay(HISTORY["mvp-validation"], Workload(1024, 128), Policy())
        self.assertEqual((dropped, used, full), ({"cb1c8560": "not repeated in the recorded session"}, 10, 12))
        self.assertIn("tie-break", found.reasons[-1])


class CliTests(unittest.TestCase):
    HARDWARE = ("--hardware", EXAMPLES / "hardware-rx9060xt.json")

    def test_plan_explain_export(self):
        with tempfile.TemporaryDirectory() as root:
            plan = Path(root) / "plan.json"
            code, out, _ = run("plan", "--model", EXAMPLES / "qwen3-8b.json", "--context", 8192, *self.HARDWARE, "--out", plan)
            self.assertEqual(code, 0)
            self.assertIn("adding partial offload", out)
            entries = json.loads(plan.read_text("utf-8"))["candidates"]
            fits = next(e["id"] for e in entries if e["status"] == memory.FEASIBLE)
            refused = next(e["id"] for e in entries if e["status"] == memory.REJECTED)
            self.assertIn("analytical", run("explain", "--plan", plan, "--configuration", fits)[1])
            code, out, _ = run("export", "--plan", plan, "--configuration", fits)
            self.assertEqual(code, 0)
            self.assertIn("never measured", out)
            command = shlex.split(out.splitlines()[-1])
            self.assertEqual(candidates.from_arguments(command).context, 8192)
            self.assertEqual(candidates.from_arguments(command).id, fits)
            self.assertEqual(run("export", "--plan", plan, "--configuration", refused)[0], 2)
            plan.write_text(plan.read_text("utf-8").replace('"context": 8192', '"context": 4096'), "utf-8")
            self.assertIn("do not match", run("export", "--plan", plan, "--configuration", fits)[2])

    def test_plan_separates_measured_from_predicted(self):
        out = run("plan", "--model", EXAMPLES / "qwen3-8b.json", "--context", 2304, *self.HARDWARE)[1]
        rows = {line.split()[0]: line for line in out.splitlines() if line.startswith("c")}
        config = HISTORY["phase-1b-recovery"].configs["U512"]
        self.assertIn(" measured ", rows[config.id])
        self.assertEqual(sum(" predicted " in r for r in rows.values()), 2)

    def test_plan_without_limits_is_not_feasible(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "h.json"
            replace(CARD, vram_limit_mib=None).save(path)
            code, out, _ = run("plan", "--model", EXAMPLES / "qwen3-8b.json", "--context", 2304, "--hardware", path)
        self.assertEqual(code, 3)
        self.assertIn("VRAM limit of this machine", out)

    def test_recommend_reports_default_and_missing_evidence(self):
        code, out, _ = run("recommend", "--results", "phase-1a", "--goal", "speed", "--prompt", 4096)
        self.assertEqual(code, 0)
        self.assertIn("tuning brought no improvement", out)
        self.assertIn("memory limit was not checked", out)
        self.assertIn("the engine default was not measured", run("recommend", "--results", "phase-1b-recovery")[1])
        code, out, _ = run("recommend", "--results", "phase-1b")
        self.assertEqual(code, 3)
        self.assertIn("no valid measurement", out)

    def test_memory_limit_applies_to_measured_configurations(self):
        code, out, _ = run("recommend", "--results", "phase-1a", *self.HARDWARE, "--vram-limit", 4500, "--goal", "speed")
        self.assertEqual(code, 0)
        self.assertRegex(out, r"RECOMMENDED: \w+ \(C\)")
        self.assertIn("Warning: measured with driver", out)

    def test_compare_refuses_to_pool(self):
        code, out, _ = run("compare", "--results", "phase-1a", "phase-1b-recovery", "phase-1b")
        self.assertEqual(code, 0)
        self.assertEqual(out.count("are not comparable"), 2)

    def test_export_of_measured_results(self):
        out = json.loads(run("export", "--results", "phase-1a", "--configuration", "A", "--format", "json")[1])
        self.assertIn("MEASURED", out["origin"])
        self.assertEqual(run("export", "--results", "phase-1b", "--configuration", "U512")[0], 2)

    def test_optimize_modes(self):
        code, out, _ = run("optimize", "--offline", "--results", "phase-1a", "--prompt", 4096)
        self.assertEqual(code, 0)
        self.assertIn("nothing was run", out)
        self.assertIn("5 of 6", out)
        with mock.patch.object(benchmark, "live") as started, mock.patch.object(subprocess, "Popen") as process:
            for phrase in ((), ("--authorize", "please")):
                code, _, err = run("optimize", "--live", "--model", "qwen3:8b", "--context", 2304, "--out", "x", *phrase)
                self.assertEqual(code, 2)
                self.assertIn("refused", err)
        started.assert_not_called()
        process.assert_not_called()

    def test_synthetic_results_are_labelled(self):
        with tempfile.TemporaryDirectory() as root:
            FakeHarness().run(benchmark.harness_config(LiveBridgeTests().feasible(), QWEN8, "m", CARD, Workload(1024), 600), False, root)
            path = Path(root) / "raw" / "run"
            self.assertIn("(SYNTHETIC", run("compare", "--results", path)[1])
            out = Path(root) / "r.json"
            run("recommend", "--results", path, "--out", out)
            self.assertTrue(json.loads(out.read_text("utf-8"))["synthetic"])

    def test_errors_are_short_and_actionable(self):
        for args, word in ((("recommend", "--results", "nope"), "Known: phase-1a"), (("explain", "--results", "phase-1a", "--configuration", "zz"), "Available"),
                           (("plan", "--model", "nope", "--context", 1024, *self.HARDWARE), "not found"), (("optimize", "--offline"), "--results")):
            code, _, err = run(*args)
            self.assertEqual(code, 2)
            self.assertIn(word, err)

    def test_inspect_names_the_blocked_part(self):
        code, out, _ = run("inspect", *self.HARDWARE, "--model", EXAMPLES / "qwen3-4b.json")
        self.assertEqual(code, 0)
        self.assertIn("BLOCKED", out)


if __name__ == "__main__":
    unittest.main()
