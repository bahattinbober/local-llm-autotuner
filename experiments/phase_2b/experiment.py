"""Sequence for Part A: baseline, bounded steps up, steps down, recovery.

The machine is passed in, so the same sequence runs on the simulator (dry run) and, after
owner approval, on real hardware (live.py). Any problem ends the run; nothing is retried.
"""

from telemetry import GIB, MIB, read_counters, read_probe, time_spread, value

HARD_TOTAL_BYTES = 6656 * MIB  # 6.5 GiB, project limit
HARD_MIN_RAM_BYTES = 2 * GIB
MAX_SPREAD_S = 3.0
SERIES = {  # row key -> (quantity, reporting process)
    "persistent_budget": ("vulkan_heap_budget_bytes", "persistent probe"),
    "persistent_engine_free": ("engine_formula_free_bytes", "persistent probe"),
    "persistent_dxgi_budget": ("dxgi_local_budget_bytes", "persistent probe"),
    "fresh_budget": ("vulkan_heap_budget_bytes", "fresh probe"),
    "fresh_engine_free": ("engine_formula_free_bytes", "fresh probe"),
}


class StopRun(Exception):
    """A safety rule or a missing measurement ended the run. Partial data is kept."""


def validate(cfg):
    problems = []
    if not 0 < cfg["total_limit_mib"] * MIB <= HARD_TOTAL_BYTES - 256 * MIB:
        problems.append("total_limit_mib must stay at least 256 MiB below the 6656 MiB hard limit")
    if cfg["min_free_ram_mib"] * MIB < HARD_MIN_RAM_BYTES:
        problems.append("min_free_ram_mib may not be below 2048")
    if not 0 < cfg["increment_mib"] <= 256:
        problems.append("increment_mib must be 1 to 256")
    steps = cfg["steps_mib"]
    if not steps or steps != sorted(set(steps)) or steps[0] <= 0 or steps[-1] > 4096 or any(s % cfg["increment_mib"] for s in steps):
        problems.append("steps_mib must rise, stay within 4096 and be multiples of increment_mib")
    if not 0 < cfg["holder_lifetime_s"] <= 600 or not 0 < cfg["run_limit_s"] <= 1800:
        problems.append("time limits out of range")
    if cfg["readings_per_level"] < 4 or not 0 < cfg["reading_interval_s"] <= 5 or not 1 <= cfg["repetitions"] <= 5:
        problems.append("sampling settings out of range")
    if problems:
        raise ValueError("; ".join(problems))


class Experiment:
    def __init__(self, cfg, machine, record):
        validate(cfg)
        self.cfg, self.machine, self.record = cfg, machine, record
        self.held, self.started = 0, machine.now()

    def counters(self):
        """A counter sample taken after this call. No sample, no experiment."""
        if self.machine.now() - self.started > self.cfg["run_limit_s"]:
            raise StopRun("run time limit reached")
        sample = self.machine.fresh_sample()
        if self.machine.violation:
            raise StopRun(f"watchdog: {self.machine.violation}")
        readings = read_counters(sample, self.machine.luid, "holder") if sample else []
        used = value(readings, "adapter_dedicated_usage_bytes")
        if used is None:
            raise StopRun("adapter memory telemetry unavailable")
        if sample.get("free_ram_gib") is None:
            raise StopRun("RAM telemetry unavailable")
        if used > HARD_TOTAL_BYTES:
            raise StopRun("dedicated GPU memory above the hard limit")
        if sample["free_ram_gib"] * GIB < self.cfg["min_free_ram_mib"] * MIB:
            raise StopRun("free RAM below the limit")
        return readings, used

    def reach(self, target, holder):
        """Move to `target` bytes in bounded steps; every step needs a new counter sample."""
        step = self.cfg["increment_mib"] * MIB
        while self.held < target:
            _, used = self.counters()
            if used + step > self.cfg["total_limit_mib"] * MIB:
                return False
            self.accept(holder.grow(step, used), self.held + step)
        if self.held > target:
            self.accept(holder.shrink(self.held - target), target)
        return True

    def accept(self, answer, expected):
        if not answer or answer.get("status") != "ok" or answer.get("requested_bytes_held") != expected:
            raise StopRun(f"holder: {(answer or {}).get('reason') or 'no valid answer'}")
        self.held = expected

    def heartbeat(self, holder):
        """Sent between all slow calls: each may take 8 s, the holder ends itself after 15 s."""
        self.accept(holder.ping(), self.held)

    def ask_probe(self, data, process):
        """A failed probe, another adapter or a missing budget ends the run."""
        readings = read_probe(data, self.machine.luid, process)
        problem = next((r.problem for r in readings if r.name == "vulkan_heap_budget_bytes" and r.value is None), None)
        return readings, problem and f"{process}: {problem}"

    def observe(self, cycle, phase, holder, probe):
        began = self.machine.now()
        for index in range(self.cfg["readings_per_level"]):
            if index:
                self.machine.sleep(self.cfg["reading_interval_s"])
            self.heartbeat(holder)
            readings, used = self.counters()
            self.heartbeat(holder)
            answer, problem = self.ask_probe(probe.read(), "persistent probe")
            readings += answer
            spread = time_spread(readings)
            # Launching a process takes time and disturbs the machine, so only late readings do it.
            if index >= self.cfg["readings_per_level"] // 2:
                self.heartbeat(holder)
                fresh, other = self.ask_probe(self.machine.fresh_probe(), "fresh probe")
                problem = problem or other
                self.heartbeat(holder)
                gaps = [g for g in (spread, time_spread([readings[0], *fresh])) if g is not None]  # 0.0 is valid
                spread = max(gaps, default=None)
                readings += fresh
            row = {"cycle": cycle, "phase": phase, "requested": self.held, "since_s": self.machine.now() - began, "external": used,
                   "time_spread_s": spread, "time_consistent": spread is not None and spread <= MAX_SPREAD_S,
                   "readings": [r.to_json() for r in readings]}
            for key, (name, process) in SERIES.items():
                if not any(r.process == process for r in readings):
                    continue  # not sampled in this snapshot, which is not the same as missing
                row[key] = value(readings, name, process) if row["time_consistent"] else None
            self.record(row)  # kept as evidence, also when it ends the run
            if problem:
                raise StopRun(problem)

    def cycle(self, number):
        self.held = 0
        with self.machine.persistent_probe() as probe, self.machine.holder() as holder:
            self.observe(number, "baseline", holder, probe)
            reached = []
            for step in self.cfg["steps_mib"]:
                if not self.reach(step * MIB, holder):
                    self.record({"note": f"cycle {number}: step {step} MiB not attempted or not completed, "
                                         f"total limit {self.cfg['total_limit_mib']} MiB"})
                    break
                self.observe(number, "up", holder, probe)
                reached.append(step)
            for step in reversed([0, *reached[:-1]]):
                self.reach(step * MIB, holder)
                self.observe(number, "down" if step else "recovery", holder, probe)

    def run(self):
        """Returns the reason for an early stop, or None."""
        try:
            for number in range(1, self.cfg["repetitions"] + 1):
                self.cycle(number)
        except StopRun as stop:
            return str(stop)
        return None
