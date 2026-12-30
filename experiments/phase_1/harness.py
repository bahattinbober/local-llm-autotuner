"""Phase 1 harness (runs 1A and 1B). Standard library only, Windows only.

    python harness.py plan                      print the experiment matrix
    python harness.py run --authorize "..."     load the model and measure
    python harness.py assess                    observe idle GPU memory; loads nothing
    python harness.py analyze <run directory>   summarize a finished run

Pass --config before the command to use another experiment. Results go next to that
experiment's configurations folder.

This is a pilot tool, not the project's future benchmark architecture.
"""

import argparse
import ctypes
import hashlib
import json
import os
import platform
import random
import re
import socket
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

import fingerprint
from analysis import analyze
from gpu_sensors import SENSORS, GpuSensors

HERE = Path(__file__).resolve().parent
AUTHORIZATION = "BENCHMARK MODE ON"
GIB = 2**30

# One JSON line per sample. A counter that cannot be read stays null, never zero.
SAMPLER = r"""
$ErrorActionPreference = 'SilentlyContinue'
$target = __PID__
while ($true) {
  $s = (Get-Counter '\GPU Adapter Memory(*)\Dedicated Usage','\GPU Adapter Memory(*)\Shared Usage','\GPU Process Memory(*)\Dedicated Usage','\GPU Process Memory(*)\Shared Usage','\GPU Engine(*)\Utilization Percentage').CounterSamples
  $o = @{ vram_total = $null; vram_process = $null; shared_process = $null; gpu_process_pct = $null; gpu_other_pct = $null; ram_process = $null; external_top = @(); adapters = @{} }
  $a = $s | Where-Object Path -like '*gpu adapter memory*dedicated usage'
  if ($a) { $o.vram_total = [long]($a | Measure-Object CookedValue -Maximum).Maximum }
  # Per adapter instance (luid_<high>_<low>_phys_<n>), so that a reader can check the identity.
  $s | Where-Object Path -like '*gpu adapter memory*' | ForEach-Object {
    if (-not $o.adapters[$_.InstanceName]) { $o.adapters[$_.InstanceName] = @{ dedicated = $null; shared = $null } }
    $o.adapters[$_.InstanceName][$(if ($_.Path -like '*shared usage') { 'shared' } else { 'dedicated' })] = [long]$_.CookedValue
  }
  $d = $s | Where-Object { $_.Path -like "*gpu process memory(pid_${target}_*dedicated usage" }
  if ($d) { $o.vram_process = [long]($d | Measure-Object CookedValue -Sum).Sum }
  $h = $s | Where-Object { $_.Path -like "*gpu process memory(pid_${target}_*shared usage" }
  if ($h) { $o.shared_process = [long]($h | Measure-Object CookedValue -Sum).Sum }
  $e = $s | Where-Object Path -like '*gpu engine*'
  if ($e) {
    $o.gpu_other_pct = [double]($e | Where-Object InstanceName -notlike "pid_${target}_*" | Measure-Object CookedValue -Sum).Sum
    $m = $e | Where-Object InstanceName -like "pid_${target}_*"
    if ($m) { $o.gpu_process_pct = [double]($m | Measure-Object CookedValue -Sum).Sum }
  }
  # Hint only: these counters can add up to more than the adapter total.
  $x = $s | Where-Object { $_.Path -like '*gpu process memory*dedicated usage' -and $_.InstanceName -notlike "pid_${target}_*" } | Sort-Object CookedValue -Descending | Select-Object -First 5
  $o.external_top = @($x | ForEach-Object { $n = [int]($_.InstanceName -replace '^pid_(\d+)_.*', '$1'); "$((Get-Process -Id $n).ProcessName):$([int]($_.CookedValue / 1MB))" })
  $p = Get-Process -Id $target
  if ($p) { $o.ram_process = [long]$p.WorkingSet64 }
  [Console]::Out.WriteLine(($o | ConvertTo-Json -Compress -Depth 4))
  [Console]::Out.Flush()
  Start-Sleep -Milliseconds 300
}
"""


class StopSession(Exception):
    """The session must end. Partial results are kept."""


# --------------------------------------------------------------- pure helpers


def expand(path):
    return Path(os.path.expandvars(path))


def sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 22):
            digest.update(chunk)
    return digest.hexdigest()


def redact(text):
    """Remove the home directory and host name from text meant for sharing."""
    for form in {str(Path.home()), Path.home().as_posix(), str(Path.home()).replace("\\", "\\\\")}:
        text = re.sub(re.escape(form), "~", text, flags=re.IGNORECASE)
    return re.sub(re.escape(socket.gethostname()), "<host>", text, flags=re.IGNORECASE)


def make_prompt(block, depth):
    """Exactly `depth` token ids. Every profile in a block gets the same prompt."""
    rng = random.Random(f"phase1-{block}-{depth}")
    return [rng.randrange(1000, 100000) for _ in range(depth)]


def parse_engine_log(text):
    """Effective settings as reported by the engine; None when not reported."""

    def last(pattern):
        found = re.findall(pattern, text)
        return found[-1] if found else None

    layers = last(r"offloaded (\d+)/(\d+) layers to GPU")
    ctx = last(r"n_ctx\s+= (\d+)")
    batch = last(r"n_batch\s+= (\d+)")
    ubatch = last(r"n_ubatch\s+= (\d+)")
    return {
        "gpu_layers": int(layers[0]) if layers else None,
        "total_layers": int(layers[1]) if layers else None,
        "n_ctx": int(ctx) if ctx else None,
        "n_batch": int(batch) if batch else None,
        "n_ubatch": int(ubatch) if ubatch else None,
        "thread_lines": sorted(set(re.findall(r"[^\n]*n_threads[^\n]*", text)))[:3],
        "device_lines": sorted(set(re.findall(r"[^\n]*(?:Vulkan0|ggml_vulkan)[^\n]*", text)))[:12],
        "flash_attn_requested": last(r"flash_attn\s+= (\S+)"),
        "flash_attn_messages": sorted(set(re.findall(r"[^\n]*Flash Attention[^\n]*", text)))[:5],
        "buffers": re.findall(r"(\S+)\s+((?:model|KV|compute|output) buffer size) =\s*([\d.]+) MiB", text),
    }


def extract_metrics(response, depth, generated):
    """Return (metrics, problems). A non-empty problem list makes the run invalid."""
    t = response.get("timings") or {}
    needed = ("prompt_n", "prompt_ms", "predicted_n", "predicted_ms")
    missing = [key for key in needed if not isinstance(t.get(key), (int, float))]
    if missing:
        return None, [f"missing timings: {', '.join(missing)}"]
    problems = []
    if t["prompt_n"] != depth:
        problems.append(f"processed {t['prompt_n']} prompt tokens, expected {depth}")
    if t.get("cache_n", 0) != 0:
        problems.append(f"{t['cache_n']} prompt tokens came from the cache")
    if t["predicted_n"] != generated:
        problems.append(f"generated {t['predicted_n']} tokens, expected {generated}")
    if response.get("truncated"):
        problems.append("prompt was truncated")
    if t["prompt_ms"] <= 0 or t["predicted_ms"] <= 0 or t["predicted_n"] < 2:
        return None, problems + ["non-positive or too short timing"]
    # N-1: the engine source defines n_gen_steps = n_gen - 1, because the first token
    # comes from the logits of the last prompt batch. Cross-check against its own rate.
    decode_tps = 1000 * (t["predicted_n"] - 1) / t["predicted_ms"]
    reported = t.get("predicted_per_second")
    if reported is not None and abs(reported - decode_tps) > 0.001 * decode_tps:
        problems.append(f"decode rate {decode_tps:.3f} differs from engine value {reported:.3f}")
    return {
        "prompt_tokens": t["prompt_n"],
        "generated_tokens": t["predicted_n"],
        "prefill_ms": t["prompt_ms"],
        "decode_ms": t["predicted_ms"],
        "prefill_tps": 1000 * t["prompt_n"] / t["prompt_ms"],
        "decode_tps": decode_tps,
        "engine_total_ms": t["prompt_ms"] + t["predicted_ms"],
    }, problems


def server_command(cfg, profile):
    return [
        str(expand(cfg["server_dir"]) / cfg["server_exe"]),
        "--model", str(expand(cfg["model_path"])),
        "--host", "127.0.0.1", "--port", str(cfg["port"]),
        *cfg["common_args"], *cfg["profiles"][profile]["args"],
    ]


def server_environment(cfg):
    """Drop inherited engine settings so that only our arguments apply."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("LLAMA_", "GGML_"))}
    base = expand(cfg["server_dir"])
    dll = base / cfg["vulkan_dll"]
    env["GGML_BACKEND_PATH"] = str(dll)
    env["PATH"] = os.pathsep.join([str(base), str(dll.parent), env.get("PATH", "")])
    env["VK_LOADER_LAYERS_DISABLE"] = "~implicit~"
    return env


def limit_violation(sample, free_ram_gib, limits):
    if free_ram_gib < limits["min_free_ram_gib"]:
        return f"free RAM {free_ram_gib:.2f} GiB below limit"
    vram, shared = sample.get("vram_total"), sample.get("shared_process")
    if vram is not None and vram / GIB > limits["max_vram_gib"]:
        return f"dedicated GPU memory {vram / GIB:.2f} GiB above limit"
    if shared is not None and shared / GIB > limits["max_process_shared_gib"]:
        return f"shared GPU memory of our process {shared / GIB:.2f} GiB above limit"
    return None


def assess_memory(samples, limit_gib, admission):
    """Admission rule: projected process + highest idle use + margin <= limit."""
    idle = [s["vram_total"] / GIB for s in samples if s.get("vram_total") is not None]
    free = [s["free_ram_gib"] for s in samples]
    other = [s["gpu_other_pct"] for s in samples if s.get("gpu_other_pct") is not None]
    result = {
        "sample_count": len(idle), "seconds": samples[-1]["time"] - samples[0]["time"] if samples else 0,
        "idle_vram_gib": None, "min_free_ram_gib": min(free) if free else None,
        "mean_background_gpu_pct": statistics.fmean(other) if other else None,
        "projected_total_gib": None, "limit_gib": limit_gib, **admission, "admitted": False,
    }
    if len(idle) < admission["min_samples"]:
        return result  # too little telemetry is a refusal, not a pass
    result["idle_vram_gib"] = {"min": min(idle), "median": statistics.median(idle), "max": max(idle),
                               "variation": max(idle) - min(idle)}
    result["projected_total_gib"] = admission["projected_process_gib"] + max(idle) + admission["margin_gib"]
    result["admitted"] = result["projected_total_gib"] <= limit_gib
    return result


# ------------------------------------------------------------ Windows helpers


def free_ram_gib():
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
            (name, ctypes.c_ulonglong)
            for name in ("total", "avail", "total_page", "avail_page", "total_virtual", "avail_virtual", "ext")
        ]

    status = Status(length=ctypes.sizeof(Status))
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
        raise OSError("GlobalMemoryStatusEx failed")
    return status.avail / GIB


def create_kill_on_close_job():
    """Children assigned to this job die with us, even if we crash."""

    class Basic(ctypes.Structure):
        _fields_ = [
            ("process_time", ctypes.c_int64), ("job_time", ctypes.c_int64), ("flags", ctypes.c_uint32),
            ("min_ws", ctypes.c_size_t), ("max_ws", ctypes.c_size_t), ("active", ctypes.c_uint32),
            ("affinity", ctypes.c_size_t), ("priority", ctypes.c_uint32), ("scheduling", ctypes.c_uint32),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [("basic", Basic), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    kernel.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_uint32]
    kernel.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    job = kernel.CreateJobObjectW(None, None)
    info = Extended()
    info.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not job or not kernel.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info)):
        raise ctypes.WinError(ctypes.get_last_error())

    def assign(process):
        if not kernel.AssignProcessToJobObject(job, int(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    return assign


def stop_process(process):
    """Stop a process we started. Never called with a foreign process."""
    if process.poll() is None:
        process.terminate()
        try:
            process.wait(10)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(10)
    return process.returncode


class Monitor:
    """Samples memory and GPU use, and stops our server when a limit is crossed.

    A separate watchdog enforces telemetry silence and the session deadline, so both
    also apply while a request is in flight.
    """

    def __init__(self, server, limits, assign, deadline=float("inf")):
        self._deadline, self._closed = deadline, threading.Event()
        self.samples, self.violation = [], None
        self._sensors = GpuSensors()
        self._server, self._limits, self._last = server, limits, time.monotonic()
        pid = server.pid if server else 0
        self._sampler = subprocess.Popen(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", SAMPLER.replace("__PID__", str(pid))],
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True,
        )
        assign(self._sampler)
        threading.Thread(target=self._read, daemon=True).start()
        threading.Thread(target=self._watch, daemon=True).start()

    def _stop(self, reason):
        if not self.violation and self._server and not self._closed.is_set():
            self.violation = reason
            stop_process(self._server)

    def _watch(self):
        while not self._closed.wait(0.5):
            now = time.monotonic()
            if now - self._last > self._limits["telemetry_silence_s"]:
                self._stop("telemetry stopped responding")
            if now > self._deadline:
                self._stop("session time budget reached")

    def _read(self):
        for line in self._sampler.stdout:
            try:
                sample = json.loads(line)
            except json.JSONDecodeError:
                continue
            if sample.get("vram_total") is not None:
                self._last = time.monotonic()  # a sample without GPU memory is not a sign of life
            free = free_ram_gib()
            self.samples.append({"time": time.time(), "free_ram_gib": round(free, 3), **sample, **self._sensors.read()})
            problem = limit_violation(sample, free, self._limits)
            if problem:
                self._stop(problem)

    def check(self):
        if self.violation:
            raise StopSession(self.violation)

    def window(self, start, end):
        return [s for s in self.samples if start <= s["time"] <= end]

    def close(self):
        self._closed.set()
        stop_process(self._sampler)


def summarize_samples(samples):
    def values(key):
        return [s[key] for s in samples if s.get(key) is not None]

    def peak(key, scale=GIB):
        found = values(key)
        return round(max(found) / scale, 3) if found else None

    other, own, free = values("gpu_other_pct"), values("gpu_process_pct"), values("free_ram_gib")
    return {
        "sample_count": len(samples),
        "peak_vram_total_gib": peak("vram_total"),
        "peak_vram_process_gib": peak("vram_process"),
        "peak_shared_process_gib": peak("shared_process"),
        "peak_ram_process_gib": peak("ram_process"),
        "min_free_ram_gib": min(free) if free else None,
        "mean_background_gpu_pct": round(sum(other) / len(other), 1) if other else None,
        "mean_process_gpu_pct": round(sum(own) / len(own), 1) if own else None,
        "sensors": {k: [min(v), max(v)] if (v := values(k)) else None for k in SENSORS},
    }


# ------------------------------------------------------------------- session

_http = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def post_completion(port, prompt, generated, timeout):
    body = {
        "prompt": prompt, "n_predict": generated, "ignore_eos": True, "cache_prompt": False,
        "temperature": 0, "seed": 1, "stream": False,
    }
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/completion", json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with _http.open(request, timeout=timeout) as reply:
        return json.load(reply)


class Session:
    def __init__(self, cfg, run_dir, assign=None, monitor=Monitor):
        self.cfg, self.dir, self.limits = cfg, run_dir, cfg["limits"]
        self.assign = assign or create_kill_on_close_job()
        self.monitor_class = monitor
        self.started = time.monotonic()

    def record(self, row):
        with open(self.dir / "results.jsonl", "a", encoding="utf-8") as handle:
            handle.write(json.dumps(row) + "\n")

    def check_budget(self):
        if time.monotonic() - self.started > self.limits["session_s"]:
            raise StopSession("session time budget reached")

    def assess(self):
        """Observe the machine without loading anything and store the evidence."""
        admission = self.cfg["admission"]
        monitor = self.monitor_class(None, self.limits, self.assign)
        try:
            time.sleep(admission["observe_s"])
        finally:
            monitor.close()
        result = assess_memory(monitor.samples, self.limits["max_vram_gib"], admission)
        (self.dir / "assessment.json").write_text(json.dumps({**result, "samples": monitor.samples}, indent=1), "utf-8")
        return result

    def wait_until_idle(self):
        """Require a quiet machine. Other programs are never touched."""
        monitor = self.monitor_class(None, self.limits, self.assign)
        try:
            deadline = time.monotonic() + self.limits["idle_wait_s"]
            reason = "GPU telemetry is unavailable"
            while time.monotonic() < deadline:
                time.sleep(1)
                self.check_budget()
                recent = [s for s in monitor.samples[-3:] if s.get("gpu_other_pct") is not None]
                if len(recent) == 3:
                    busy = sum(s["gpu_other_pct"] for s in recent) / 3
                    totals = [s["vram_total"] for s in recent]
                    last = {**recent[-1], "vram_total": None if None in totals else max(totals)}
                    if busy > self.limits["max_background_gpu_pct"]:
                        reason = f"background GPU activity {busy:.0f}% did not settle"
                    elif last["free_ram_gib"] < self.limits["min_start_ram_gib"]:
                        reason = f"only {last['free_ram_gib']} GiB RAM free before start"
                    elif last["vram_total"] is None:
                        reason = "GPU memory telemetry unavailable"
                    elif last["vram_total"] / GIB > self.limits["max_start_vram_gib"]:
                        reason = f"{last['vram_total'] / GIB:.2f} GiB of GPU memory already in use before start"
                    else:
                        return last
            raise StopSession(reason)
        finally:
            monitor.close()

    def run_profile(self, name, requests, block):
        """One fresh server process; `requests` is a list of (kind, depth, generated)."""
        self.check_budget()
        before = self.wait_until_idle()
        label = f"{'smoke' if block is None else f'block{block}'}-{name}"
        log_path = self.dir / f"{label}.log"
        started = time.monotonic()
        with open(log_path, "wb") as log:
            server = subprocess.Popen(
                server_command(self.cfg, name), stdout=log, stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL, env=server_environment(self.cfg),
            )
        monitor = None
        try:
            self.assign(server)
            monitor = self.monitor_class(server, self.limits, self.assign, self.started + self.limits["session_s"])
            self.wait_until_ready(server, monitor)
            load_s = time.monotonic() - started
            engine = parse_engine_log(log_path.read_text("utf-8", "replace"))
            expected = self.cfg["profiles"][name]["expected_gpu_layers"]
            self.record({"kind": "process", "block": block, "profile": name, "load_s": load_s,
                         "engine": engine, "machine_before": before})
            capacity = int(self.cfg["common_args"][self.cfg["common_args"].index("--ctx-size") + 1])
            if engine["n_ctx"] != capacity:
                raise StopSession(f"profile {name}: context capacity {engine['n_ctx']}, expected {capacity}")
            # null means "record what the engine chose", but never a silent CPU run
            if engine["gpu_layers"] != expected if expected is not None else not engine["gpu_layers"]:
                raise StopSession(f"profile {name}: {engine['gpu_layers']} GPU layers reported, expected {expected}")
            for kind, depth, generated in requests:
                self.check_budget()
                self.measure(name, block, kind, depth, generated, monitor)
        finally:
            code = stop_process(server)
            if monitor:
                monitor.close()
                (self.dir / f"{label}.telemetry.json").write_text(json.dumps(monitor.samples), "utf-8")
            print(f"  {label}: server stopped (exit {code})", flush=True)

    def wait_until_ready(self, server, monitor):
        deadline = time.monotonic() + self.limits["load_s"]
        while time.monotonic() < deadline:
            monitor.check()
            if server.poll() is not None:
                raise StopSession(f"server exited during load with code {server.returncode}")
            try:
                with _http.open(f"http://127.0.0.1:{self.cfg['port']}/health", timeout=2) as reply:
                    if reply.status == 200:
                        return
            except (urllib.error.URLError, OSError):
                pass
            time.sleep(0.25)
        raise StopSession("server load timed out")

    def measure(self, name, block, kind, depth, generated, monitor):
        row = {"kind": kind, "block": block, "profile": name, "depth": depth,
               "started_at": datetime.now(timezone.utc).isoformat()}
        wall, clock = time.time(), time.perf_counter()
        failure = None
        try:
            prompt = make_prompt(kind if block is None or kind != "measured" else block, depth)
            response = post_completion(self.cfg["port"], prompt, generated, self.limits["request_s"])
            row["client_ms"] = 1000 * (time.perf_counter() - clock)
            row["timings"] = response.get("timings")
            row["metrics"], row["problems"] = extract_metrics(response, depth, generated)
        except (urllib.error.URLError, OSError, ValueError) as error:
            failure = f"request failed: {error}"
            row["metrics"], row["problems"] = None, [failure]
        row["telemetry"] = summarize_samples(monitor.window(wall, time.time()))
        busy = row["telemetry"]["mean_background_gpu_pct"]
        row["interference"] = None if busy is None else busy > self.limits["max_background_gpu_pct"]
        if monitor.violation:
            row["problems"].append(monitor.violation)
        row["valid"] = not row["problems"]
        self.record(row)
        m = row["metrics"]
        text = f"prefill {m['prefill_tps']:.1f} t/s, decode {m['decode_tps']:.1f} t/s" if m else "no metrics"
        print(f"  {kind} {name} depth={depth}: {text} {row['problems'] or ''}", flush=True)
        monitor.check()
        if failure or (kind == "smoke" and not row["valid"]):
            raise StopSession("; ".join(row["problems"]))

    def execute(self, smoke_only=False):
        cfg = self.cfg
        smoke = cfg["smoke"]
        if "admission" in cfg:
            result = self.assess()
            if not result["admitted"]:
                raise StopSession(f"not admitted, nothing was loaded: projected {result['projected_total_gib']} GiB "
                                  f"with margin, limit {result['limit_gib']} GiB, {result['sample_count']} samples")
        self.run_profile(smoke.get("profile", "A"), [("smoke", smoke["depth"], smoke["generated_tokens"])], None)
        if smoke_only:
            return
        steps = cfg["warmup"] if isinstance(cfg["warmup"], list) else [cfg["warmup"]]
        warmups = [("warmup", step["depth"], step["generated_tokens"]) for step in steps]
        for number, block in enumerate(cfg["blocks"], 1):
            for name in block["profiles"]:
                time.sleep(self.limits["pause_s"])
                requests = [("measured", depth, cfg["generated_tokens"]) for depth in block["depths"]]
                self.run_profile(name, [*warmups, *requests], number)


# ------------------------------------------------------------------ commands


def verify_files(cfg):
    base = expand(cfg["server_dir"])
    for path, expected in (
        (base / cfg["server_exe"], cfg["server_sha256"]),
        (base / cfg["vulkan_dll"], cfg["vulkan_sha256"]),
        (expand(cfg["model_path"]), cfg["model_sha256"]),
    ):
        if not path.is_file():
            raise StopSession(f"missing file: {path.name}")
        if sha256(path) != expected:
            raise StopSession(f"hash changed: {path.name}; review it before measuring")


def print_plan(cfg):
    measured = 0
    for number, block in enumerate(cfg["blocks"], 1):
        for name in block["profiles"]:
            for depth in block["depths"]:
                measured += 1
                print(f"{measured:2} block {number}  profile {name}  depth {depth:5}  generate {cfg['generated_tokens']}")
    for name, profile in cfg["profiles"].items():
        print(f"{name}: {profile['label']}\n   {redact(' '.join(server_command(cfg, name)))}")
    steps = len(cfg["warmup"]) if isinstance(cfg["warmup"], list) else 1
    print(f"{measured} measured requests, {steps * sum(len(b['profiles']) for b in cfg['blocks'])} warm-ups, 1 smoke test")


def run(cfg, smoke_only, output=HERE):
    run_dir = output / "raw" / datetime.now().strftime("%Y%m%d-%H%M%S")
    run_dir.mkdir(parents=True)
    manifest = {
        "schema_version": fingerprint.MANIFEST_SCHEMA_VERSION,
        "experiment_id": cfg["experiment_id"], "started_at": datetime.now(timezone.utc).isoformat(),
        "os": platform.platform(), "python": platform.python_version(), "smoke_only": smoke_only,
        "config": cfg, "commands": {p: redact(" ".join(server_command(cfg, p))) for p in cfg["profiles"]},
        "environment": {}, "status": "running", "stop_reason": None,
    }
    try:
        verify_files(cfg)  # the hashes below are therefore verified, not copied
        manifest["environment"] = fingerprint.collect(
            {k: cfg[f"{k}_sha256"] for k in ("server", "vulkan", "model")}, cfg.get("gpu"),
            probe=fingerprint.run_probe if cfg.get("native_probe") else None)  # opt-in: unverified helper
        with socket.socket() as probe:
            if probe.connect_ex(("127.0.0.1", cfg["port"])) == 0:
                raise StopSession(f"port {cfg['port']} is already in use")
        Session(cfg, run_dir).execute(smoke_only)
        manifest["status"] = "complete"
    except StopSession as stop:
        manifest.update(status="stopped", stop_reason=redact(str(stop)))
    except KeyboardInterrupt:
        manifest.update(status="stopped", stop_reason="interrupted by the owner")
    except Exception as error:
        manifest.update(status="failed", stop_reason=redact(repr(error)))
        raise
    finally:
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        (run_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), "utf-8")
        print(f"{manifest['status']}: {manifest['stop_reason'] or 'ok'}\nresults: {run_dir}")
    return 0 if manifest["status"] == "complete" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=HERE / "configurations" / "pilot.json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    run_parser = commands.add_parser("run")
    run_parser.add_argument("--authorize", default="")
    run_parser.add_argument("--smoke-only", action="store_true")
    commands.add_parser("assess")
    commands.add_parser("analyze").add_argument("run_dir", type=Path)
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text("utf-8"))
    output = args.config.resolve().parent.parent
    authorization = cfg.get("authorization", AUTHORIZATION)
    if args.command == "plan":
        print_plan(cfg)
        return 0
    if args.command == "assess":
        run_dir = output / "raw" / f"assess-{datetime.now():%Y%m%d-%H%M%S}"
        run_dir.mkdir(parents=True)
        print(json.dumps(Session(cfg, run_dir).assess(), indent=2))
        return 0
    if args.command == "analyze":
        rows = [json.loads(line) for line in (args.run_dir / "results.jsonl").read_text("utf-8").splitlines()]
        out = output / "processed" / f"{args.run_dir.name}.json"
        out.parent.mkdir(exist_ok=True)
        out.write_text(json.dumps(analyze(rows, cfg["analysis"]), indent=2), "utf-8")
        print(out)
        return 0
    if args.authorize != authorization:
        print(f'Refused: this loads a model. The owner must authorize it with --authorize "{authorization}".')
        return 2
    return run(cfg, args.smoke_only, output)


if __name__ == "__main__":
    sys.exit(main())
