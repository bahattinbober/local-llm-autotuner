"""GPU memory accounting diagnostics (Phase 2B). Working name: VRAMGuard.

    python vramguard.py plan                                 show the experiment, touch nothing
    python vramguard.py dry-run fixtures/constant.json       simulate; output is SYNTHETIC
    python vramguard.py report <run directory>               analyze again
    python vramguard.py run --authorize "..."                REAL GPU MEMORY; owner approval only
"""

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import responsiveness
from experiment import SERIES, Experiment, validate
from simulate import SimulatedMachine
from telemetry import MIB, QUANTITIES, mib

HERE = Path(__file__).resolve().parent
AUTHORIZATION = "PHASE 2B-2 HARDWARE TEST ON"
NOTES = [
    "Readings from different processes are not the same quantity; see the scope column.",
    "A budget that stays constant without memory pressure is documented Windows behaviour, not a defect.",
    "Adapter use includes the desktop and other programs, so changes are not caused by the holder alone.",
    "Requested memory is not proof of residency; only the adapter counter change is used.",
    "One machine and one driver. Nothing here shows a slowdown or a llama.cpp admission problem.",
]


def table(header, rows):
    return ["| " + " | ".join(header) + " |", "|" + "---|" * len(header), *("| " + " | ".join(map(str, r)) + " |" for r in rows), ""]


def build_report(run_dir):
    meta = json.loads((run_dir / "manifest.json").read_text("utf-8"))
    rows = [json.loads(line) for line in (run_dir / "rows.jsonl").read_text("utf-8").splitlines()]
    data = [r for r in rows if "phase" in r]
    results = {key: responsiveness.analyze(data, key, meta["config"]["repetitions"]) for key in SERIES} if data else {}
    warnings = [r["note"] for r in rows if "note" in r]
    late = sum(not r["time_consistent"] for r in data)
    if late:
        warnings.append(f"{late} snapshot(s) with inconsistent timestamps were not used")
    problems = {}
    for r in data:
        for x in r["readings"]:
            if x["problem"]:
                key = f"{x['name']} ({x['process']}): {x['problem']}"
                problems[key] = problems.get(key, 0) + 1
    warnings += [f"{k} [{n}x]" for k, n in problems.items()]
    report = {"synthetic": meta["synthetic"], "status": meta["status"], "stop_reason": meta["stop_reason"], "environment": meta["environment"],
              "results": results, "warnings": warnings, "limitations": NOTES}
    (run_dir / "report.json").write_text(json.dumps(report, indent=1), "utf-8")

    title = "SYNTHETIC DATA - NOT A HARDWARE MEASUREMENT" if meta["synthetic"] else "Hardware measurement"
    out = [f"# GPU memory accounting report: {title}", "", f"Status: {meta['status']}. {meta['stop_reason'] or ''}", ""]
    if data:
        out += ["## Baseline (first snapshot with every source)", ""]
        first = next((r for r in data if any(x["process"] == "fresh probe" for x in r["readings"])), data[0])
        out += table(["Quantity", "Value", "Scope", "Reported by", "Source"],
                     [[f"`{x['name']}` {x['detail']}", mib(x["value"]), x["scope"], x["process"], x["source"]] for x in first["readings"]])
    show = lambda v: "-" if v is None else f"{v:.2f}"
    for key, result in results.items():
        name, process = SERIES[key]
        out += [f"## `{name}`, {process}", "", f"- Guarded rule (primary): **{result['guarded_outcome']}**",
                f"- Registered rule: **{result['registered_outcome']}**", ""]
        lines = []
        for c in result["cycles"]:
            for p in c["points"]:
                lines.append([c["cycle"], p["phase"], mib(p["requested"]), "-" if p["rise"] is None else mib(p["rise"]), "-" if p["fall"] is None else mib(p["fall"]),
                              show(p["responsiveness"]), show(p["uncertainty"]), p["reason"] or "valid"])
            if c["nonlinear"]:
                warnings.append(f"{key}, cycle {c['cycle']}: response is not proportional; one ratio does not describe it")
        out += table(["Cycle", "Phase", "Requested", "Measured rise", "Reported fall", "Responsiveness", "±", "State"], lines)
    out += ["## Environment", "", "```json", json.dumps(meta["environment"], indent=1), "```", ""]
    out += ["## Warnings", "", *([f"- {w}" for w in dict.fromkeys(warnings)] or ["- none"]), "", "## Limitations", "", *[f"- {n}" for n in NOTES], ""]
    (run_dir / "report.md").write_text("\n".join(out), "utf-8")
    return report


def execute(cfg, machine, run_dir, synthetic, environment):
    run_dir.mkdir(parents=True)
    meta = {"schema_version": 2, "experiment_id": cfg["experiment_id"], "synthetic": synthetic, "started_at": datetime.now(timezone.utc).isoformat(),
            "config": cfg, "environment": environment, "quantities": QUANTITIES, "status": "failed", "stop_reason": "unexpected error"}
    try:
        with open(run_dir / "rows.jsonl", "a", encoding="utf-8") as handle:
            def record(row):
                handle.write(json.dumps({"synthetic": synthetic, **row}) + "\n")
                handle.flush()

            reason = Experiment(cfg, machine, record).run()
        meta.update(status="stopped" if reason else "complete", stop_reason=reason)
    except KeyboardInterrupt:
        meta.update(status="stopped", stop_reason="interrupted by the owner")
    finally:
        meta["finished_at"] = datetime.now(timezone.utc).isoformat()
        (run_dir / "manifest.json").write_text(json.dumps(meta, indent=1), "utf-8")
    build_report(run_dir)
    print(f"{'SYNTHETIC ' if synthetic else ''}{meta['status']}: {meta['stop_reason'] or 'ok'}\n{run_dir / 'report.md'}")
    return 0 if meta["status"] == "complete" else 1


def run_live(cfg):
    import live  # imported only here, after authorization

    machine = live.LiveMachine(cfg)
    first = machine.identify()
    if not machine.luid:
        print("Stopped: the probe did not identify the selected GPU")
        return 1
    build = {f"{n}.exe": live.harness.sha256(machine.build / f"{n}.exe") for n in ("vg_probe", "vg_hold")}
    environment = live.fingerprint.collect(build, cfg["gpu"], probe=lambda selector: (first, None))
    return execute(cfg, machine, HERE / "raw" / datetime.now().strftime("%Y%m%d-%H%M%S"), False, environment)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", type=Path, default=HERE / "configurations" / "part_a.json")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("plan")
    dry = commands.add_parser("dry-run")
    dry.add_argument("fixture", type=Path)
    dry.add_argument("--out", type=Path)
    commands.add_parser("report").add_argument("run_dir", type=Path)
    commands.add_parser("run").add_argument("--authorize", default="")
    args = parser.parse_args(argv)
    if args.command == "report":
        build_report(args.run_dir)
        return 0
    cfg = json.loads(args.config.read_text("utf-8"))
    validate(cfg)
    if args.command == "plan":
        levels = 2 * len(cfg["steps_mib"]) + 1
        print(json.dumps(cfg, indent=1))
        print(f"{cfg['repetitions']} cycles x {levels} levels x {cfg['readings_per_level']} readings; run limit {cfg['run_limit_s']} s")
        return 0
    if args.command == "dry-run":
        fixture = json.loads(args.fixture.read_text("utf-8"))
        if fixture.get("synthetic") is not True:
            raise ValueError("a dry-run fixture must be marked synthetic")
        out = args.out or HERE / "raw" / f"synthetic-{args.fixture.stem}-{datetime.now():%Y%m%d-%H%M%S}"
        environment = {"note": "SYNTHETIC: simulated machine, no hardware was read", "scenario": fixture}
        return execute(cfg, SimulatedMachine(fixture["scenario"]), out, True, environment)
    if args.authorize != AUTHORIZATION:
        print(f'Refused: this holds real GPU memory. The owner must authorize it with --authorize "{AUTHORIZATION}".')
        return 2
    return run_live(cfg)


if __name__ == "__main__":
    sys.exit(main())
