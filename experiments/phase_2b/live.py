"""Real machine for Part A. NOT EXECUTED in Phase 2B-1; needs the owner's authorization.

Three independent layers can end the memory holder: its own limits and timers (vg_hold),
the Phase 1 Monitor (a separate sampler process that stops the holder on a limit, on silent
telemetry or at the deadline), and the kill-on-close job if this program dies.
"""

import json
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from queue import Empty, Queue

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "phase_1"))
import fingerprint  # noqa: E402
import harness  # noqa: E402
from experiment import StopRun  # noqa: E402

COUNTER_DELAY_S = 1.2  # a sample that arrives this soon may have been taken before the call


class LineProcess:
    """One JSON answer per command line. A late or invalid answer is None."""

    def __init__(self, command, assign):
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
        try:
            assign(self.process)
        except OSError:
            harness.stop_process(self.process)
            raise
        self.lines = Queue()
        threading.Thread(target=lambda: [self.lines.put(line) for line in self.process.stdout], daemon=True).start()

    def answer(self, timeout=8):
        try:
            return json.loads(self.lines.get(timeout=timeout))
        except (Empty, json.JSONDecodeError):
            return None

    def ask(self, command):
        try:
            self.process.stdin.write(command + "\n")
            self.process.stdin.flush()
        except OSError:
            return None
        return self.answer()

    def close(self):
        try:
            self.process.stdin.close()  # normal end: the helper releases and exits
            self.process.wait(5)
        except (OSError, subprocess.TimeoutExpired):
            pass
        harness.stop_process(self.process)
        self.process.stdout.close()


class Holder(LineProcess):
    def ping(self): return self.ask("ping")

    def grow(self, count, used): return self.ask(f"grow {count} {used}")

    def shrink(self, count): return self.ask(f"shrink {count}")


class LiveMachine:
    def __init__(self, cfg, build=HERE / "build", holder_mode=None, probe_command=None, monitor=harness.Monitor):
        self.cfg, self.build, self.assign = cfg, Path(build), harness.create_kill_on_close_job()
        self.monitor_class, self.monitor = monitor, None
        self.holder_mode = holder_mode  # tests pass ["--dry-run"]
        self.probe_command = probe_command or [str(self.build / "vg_probe.exe"), "--live", "--serve", "--select", cfg["gpu"]]
        self.luid = None

    def identify(self):
        """Fix the adapter once; later answers must come from the same LUID."""
        data = self.fresh_probe()
        if data and data.get("status") == "ok":
            self.luid = data["device"].get("adapter_luid")
        return data

    @property
    def violation(self): return self.monitor.violation if self.monitor else None

    def now(self): return time.time()

    def sleep(self, seconds): time.sleep(seconds)

    def fresh_probe(self):
        return fingerprint.run_probe(self.cfg["gpu"], self.build / "vg_probe.exe", timeout=8)[0]

    def fresh_sample(self):
        begin = time.time()
        while time.time() < begin + 8:
            if self.monitor.violation:
                return None
            newest = self.monitor.samples[-1] if self.monitor.samples else None
            if newest and newest["time"] > begin + COUNTER_DELAY_S:
                return newest
            time.sleep(0.1)
        return None

    @contextmanager
    def persistent_probe(self):
        process = LineProcess(self.probe_command, self.assign)
        process.read = lambda: process.ask("read")
        try:
            yield process
        finally:
            process.close()

    @contextmanager
    def holder(self):
        mode = self.holder_mode or ["--live", "--luid", self.luid]
        holder = Holder([str(self.build / "vg_hold.exe"), *mode, "--total-mib", str(self.cfg["total_limit_mib"]),
                         "--hold-mib", str(self.cfg["steps_mib"][-1]), "--lifetime-s", str(self.cfg["holder_lifetime_s"])], self.assign)
        limits = {"max_vram_gib": 6.5, "min_free_ram_gib": self.cfg["min_free_ram_mib"] / 1024,
                  "max_process_shared_gib": 0.25, "telemetry_silence_s": 6}
        try:
            self.monitor = self.monitor_class(holder.process, limits, self.assign, time.monotonic() + self.cfg["holder_lifetime_s"])
            if (holder.answer() or {}).get("status") != "ready":
                raise StopRun("memory holder did not start")
            yield holder
        finally:
            holder.close()
            if self.monitor:
                self.monitor.close()
