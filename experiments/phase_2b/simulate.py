"""Simulated machine for the dry run and the tests. Every number it produces is SYNTHETIC."""

import random
from contextlib import contextmanager

from telemetry import GIB, MIB

LUID = "0x00000000_0x0000abcd"


class SimulatedMachine:
    """`scenario` fields (MiB): capacity, budget, external, response, threshold, lag_s,
    release_response, noise, plus `events`: list of [time_s, what, value]."""

    luid = LUID

    def __init__(self, scenario):
        self.s = {"capacity": 8144, "budget": 7275, "external": 900, "response": 0.0, "threshold": 0, "lag_s": 0,
                  "release_response": None, "noise": 0, "events": [], **scenario}
        self.time, self.held, self.peak = 0.0, 0, 0
        self.history, self.rng = [(0.0, 0)], random.Random(1)
        self.grow_calls, self.open_holders = 0, 0

    @property
    def violation(self): return self.event("watchdog")

    def now(self): return self.time

    def sleep(self, seconds): self.time += seconds

    def event(self, what):
        active = [v for t, w, v in self.s["events"] if w == what and t <= self.time]
        return active[-1] if active else None

    def noise(self):
        return self.rng.randint(-self.s["noise"], self.s["noise"]) * MIB if self.s["noise"] else 0

    def set_held(self, value):
        self.held = value
        self.history.append((self.time, value))

    def fresh_sample(self):
        self.time += 1.4  # counter period seen in Phase 1
        if self.event("no_telemetry"):
            return None
        used = (self.event("external") or self.s["external"]) * MIB + self.held + self.noise()
        return {"time": self.time, "free_ram_gib": self.event("free_ram_gib") or 8.0, "vram_process": self.held, "shared_process": 0,
                "adapters": {f"luid_{LUID}_phys_0": {"dedicated": used, "shared": 100 * MIB}, "luid_0x00000000_0x00000001_phys_0": {"dedicated": 0, "shared": 0}}}

    def probe_json(self):
        s = self.s
        seen = [v for t, v in self.history if t <= self.time - s["lag_s"]]
        held = seen[-1] if seen else 0
        self.peak = max(self.peak, held)
        response = s["response"]
        if s["release_response"] is not None and held < self.peak:  # hysteresis on the way down
            fall = response * self.peak - s["release_response"] * (self.peak - held)
        else:
            fall = response * max(0, held - s["threshold"] * MIB)
        budget = None if self.event("no_budget") else [{"index": 0, "budget_bytes": int(s["budget"] * MIB - fall + self.noise()), "usage_bytes": 0}]
        return {"status": "ok", "time_unix_ms": int(self.time * 1000), "device": {
            "adapter_luid": LUID, "heaps": [{"index": 0, "size_bytes": s["capacity"] * MIB, "flags": 1, "device_local": True}]},
            "budget": budget, "dxgi": None}

    def fresh_probe(self):
        return self.probe_json()

    @contextmanager
    def persistent_probe(self):
        machine = self

        class Probe:
            def read(self): return machine.probe_json()

        yield Probe()

    @contextmanager
    def holder(self):
        machine = self

        class Holder:
            def ping(self): return self.reply()

            def grow(self, count, used):
                machine.grow_calls += 1
                if machine.event("holder_dies"):
                    return None
                machine.set_held(machine.held + count)
                return self.reply()

            def shrink(self, count):
                machine.set_held(machine.held - count)
                return self.reply()

            def reply(self): return {"status": "ok", "reason": "", "requested_bytes_held": machine.held}

        self.open_holders += 1
        try:
            yield Holder()
        finally:
            self.set_held(0)
            self.peak = 0
            self.open_holders -= 1
