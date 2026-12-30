"""Command line. Every command is offline except `optimize --live`, which needs a phrase."""

import argparse
import json
import sys
from dataclasses import asdict, replace
from pathlib import Path

from autotuner import AutotunerError, __version__, benchmark, candidates, hardware, memory, model, optimizer, results


def table(header, rows):
    rows = [[str(c) for c in r] for r in rows]
    widths = [max(len(r[i]) for r in [header, *rows]) for i in range(len(header))]
    line = lambda r: "  ".join(c.ljust(w) for c, w in zip(r, widths)).rstrip()
    print(line(header))
    print("  ".join("-" * w for w in widths))
    for r in rows:
        print(line(r))


def show(value, unit=" MiB"):
    return "unknown" if value is None else f"{value:.0f}{unit}"


def read_hardware(args):
    found = hardware.load_hardware(args.hardware) if args.hardware else hardware.detect()
    changes = {k: v for k, v in (("vram_limit_mib", args.vram_limit), ("min_free_ram_mib", args.min_free_ram), ("vram_used_mib", args.used_vram)) if v is not None}
    return replace(found, **changes)


def measured_peak(config, target, machine):
    """Highest recorded peak of exactly this configuration, model and driver, or None."""
    found = []
    for data in results.catalog().values():
        if not target.sha256 or data.model_sha256 != target.sha256 or not machine.driver or data.driver != machine.driver:
            continue
        for name, other in data.configs.items():
            peaks = [o.vram_mib for o in data.observations.get(name, []) if o.vram_mib is not None]
            if other == config and peaks:
                found.append((max(peaks), f"{data.name}/{name}"))
    return max(found, default=None)


def assess(config, target, machine, context):
    wrong = candidates.problems(config, target, context)
    if wrong:
        return memory.Assessment(memory.REJECTED, (), None, tuple(wrong))
    return memory.assess(config, target, machine, measured_peak(config, target, machine))


def cmd_inspect(args):
    machine = read_hardware(args)
    level, why = hardware.support(machine)
    print(f"Platform support: {level} ({why})")
    for key, value in asdict(machine).items():
        if key != "note" or value:
            print(f"  {key:<18} {'unknown' if value is None else value}")
    if args.save_hardware:
        machine.save(args.save_hardware)
    if args.model:
        m = model.load_model(args.model)
        print(f"Model: {m.name}\n  architecture       {m.architecture}\n  layers             {m.layers}\n  trained context    {m.trained_context}\n"
              f"  weights on GPU     {(sum(m.layer_bytes) + m.output_bytes) / (1 << 20):.0f} MiB with full offload")
        parts = memory.gpu_parts(candidates.Config(1024), m)
        print(f"  KV cache           {show(parts[1].mib) if len(parts) > 1 else 'unknown'} per 1024 tokens (f16)")
        if args.save_model:
            m.save(args.save_model)
    print("Recorded results:")
    for data in results.catalog().values():
        print(f"  {data.name:<18} {data.model_name}, context {data.context}, driver {data.driver}, {sum(map(len, data.observations.values()))} valid measurements, {data.status}")
    print("Native VRAMGuard helpers: BLOCKED / UNVERIFIED (D-034); not used by this tool")
    return 0


def make_plan(args, target, machine):
    options = candidates.generate(target, args.context, machine.physical_cores, args.allow_kv_quantization, args.partial_offload)
    checked = [(c, assess(c, target, machine, args.context)) for c in options]
    if not args.partial_offload and target.layers and all(a.status == memory.REJECTED for _, a in checked):
        print("Full offload does not fit; adding partial offload.")
        args.partial_offload = True
        return make_plan(args, target, machine)
    return checked


def basis(assessment):
    if not assessment.parts:
        return "-"
    return "measured" if assessment.parts[0].evidence == "measured" else "predicted"


def cmd_plan(args):
    target, machine = model.load_model(args.model), read_hardware(args)
    level, why = hardware.support(machine)
    checked = make_plan(args, target, machine)
    print(f"{target.name}, context {checked[0][0].context} (required {args.context}); platform: {level} ({why})")
    print("Nothing was loaded. Basis: predicted = before loading; measured = recorded peak of the same configuration, model and driver.\n")
    table(["ID", "Status", "Process", "Basis", "With margin", "Configuration"],
          [[c.id, a.status, show(a.process_mib) if a.parts else "-", basis(a), show(a.total_mib) if a.parts else "-", c.label()] for c, a in checked])
    print()
    for c, a in checked:
        if a.status != memory.FEASIBLE:
            print(f"{c.id}: {'; '.join(a.reasons)}")
    if args.allow_kv_quantization:
        print("Note: a quantized KV cache can change model output. Quality is not measured by this tool.")
    if args.out:
        Path(args.out).write_text(json.dumps({"kind": "autotuner-plan", "model": target.name, "required_context": args.context, "candidates": [
            {"id": c.id, "config": asdict(c), "status": a.status, "reasons": a.reasons, "parts": [asdict(p) for p in a.parts]} for c, a in checked]}, indent=1), "utf-8")
        print(f"saved: {args.out}")
    return 0 if any(a.status == memory.FEASIBLE for _, a in checked) else 3


def change(new, old):
    """Relative change without a meaningless minus zero."""
    return f"{round(new / old - 1, 2) + 0.0:+.0%}"


def rate(r, digits=1):
    return "-" if r is None else f"{r.mean:.{digits}f} [{r.low:.{digits}f}-{r.high:.{digits}f}]"


def header(data):
    print(f"Results: {data.name} ({data.label.upper()}, {data.status})\n  {data.model_name}, context {data.context}, driver {data.driver or 'unknown'}, engine {data.engine}")


def print_scores(decision):
    rows = []
    for s in decision.scores:
        state = s.rejected or (f"dominated by {s.dominated_by}" if s.dominated_by else "SELECTED" if s is decision.chosen else "candidate")
        rows.append([s.config.id, s.name, rate(s.metrics.get("decode")), rate(s.metrics.get("prefill"), 0), rate(s.metrics.get("vram"), 0), rate(s.latency, 2), state])
    table(["ID", "Profile", "Decode tok/s", "Prefill tok/s", "GPU MiB", "Latency s", "State"], rows)


def policy_from(args, goal=None):
    return optimizer.Policy(goal or args.goal, args.speed_margin, args.memory_margin, args.memory_weight, min_decode_tps=args.min_decode)


def memory_limit(args, data):
    """Constraint from a hardware file; without one the limit is not checked."""
    if not args.hardware:
        return None
    machine = read_hardware(args)
    if machine.vram_limit_mib is None or machine.vram_used_mib is None:
        raise AutotunerError("the hardware file needs vram_limit_mib and vram_used_mib to check memory")

    def check(score):
        if not score.metrics:
            return None
        total = score.metrics["vram"].high + machine.vram_used_mib + memory.MARGIN_MIB
        return f"needs {total:.0f} MiB with other programs and margin, limit {machine.vram_limit_mib:.0f}" if total > machine.vram_limit_mib else None

    if machine.driver != data.driver:
        print(f"Warning: measured with driver {data.driver}, this machine has {machine.driver}. Speeds may differ.")
    return check


def cmd_compare(args):
    sets = [results.load_results(r) for r in args.results]
    for data in sets:
        header(data)
        depths = sorted({o.depth for rows in data.observations.values() for o in rows})
        for depth in depths:
            print(f"\nPrompt depth {depth}, {args.generate} generated tokens; mean [min-max] over blocks of one session")
            print_scores(optimizer.recommend(data, optimizer.Workload(depth, args.generate), policy_from(args, "balanced")) if depth + args.generate <= data.context
                         else optimizer.Decision("", None, optimizer.summarize(data, optimizer.Workload(depth, args.generate), policy_from(args, "balanced"))[1], depth, None, None, []))
        if not depths:
            print("  no valid measurement; nothing is compared")
        for text in data.excluded:
            print(f"  excluded: {text}")
        print()
    for other in sets[1:]:
        gaps = sets[0].differences(other)
        print(f"{sets[0].name} and {other.name} " + (f"are not comparable: {'; '.join(gaps)}" if gaps else "have the same setup, but are separate sessions and are not pooled"))
    return 0


def print_decision(decision, data):
    print(f"\nWorkload: {decision.workload.prompt_tokens} prompt + {decision.workload.generated_tokens} generated tokens; speeds measured at depth {decision.depth}")
    print("Latency is calculated from measured speeds.\n")
    print_scores(decision)
    print(f"\n{decision.status}" + (f": {decision.chosen.config.id} ({decision.chosen.name})" if decision.chosen else ""))
    for reason in decision.reasons:
        print(f"  - {reason}")
    if decision.chosen:
        baseline = next((s for s in decision.scores if s.config.fit and s.metrics), None)
        if baseline is decision.chosen:
            print("  - this is the engine default: tuning brought no improvement here")
        elif baseline:
            print(f"  - against the engine default ({baseline.name}): latency {change(decision.chosen.latency.mean, baseline.latency.mean)}, "
                  f"GPU memory {change(decision.chosen.metrics['vram'].mean, baseline.metrics['vram'].mean)}")
            if "tie-break" in decision.reasons[-1] and not baseline.dominated_by:
                print("  - keeping the engine default is just as good here")
        else:
            print("  - the engine default was not measured, so no improvement over it can be claimed")
        print(f"  - evidence: {decision.chosen.metrics['decode'].n} repetitions in one session of {data.name}; valid for this model, driver and context only")


def cmd_recommend(args):
    data = results.load_results(args.results)
    header(data)
    limit = memory_limit(args, data)
    if not limit:
        print("Warning: no --hardware file, so the memory limit was not checked.")
    decision = optimizer.recommend(data, optimizer.Workload(args.prompt, args.generate), policy_from(args), limit)
    print_decision(decision, data)
    if args.out:
        chosen = decision.chosen
        Path(args.out).write_text(json.dumps({
            "kind": "autotuner-recommendation", "synthetic": data.synthetic, "results": data.name, "status": decision.status, "reasons": decision.reasons,
            "policy": asdict(decision.policy), "workload": asdict(decision.workload), "memory_limit_checked": bool(limit),
            "configuration": chosen and {"id": chosen.config.id, "profile": chosen.name, "arguments": chosen.config.arguments()}}, indent=1), "utf-8")
        print(f"saved: {args.out}")
    return 0 if decision.chosen else 3


def from_plan(path, wanted):
    try:
        plan = json.loads(Path(path).read_text("utf-8"))
        if plan["kind"] != "autotuner-plan":
            raise KeyError("kind")
        for entry in plan["candidates"]:
            if entry["id"] == wanted:
                config = candidates.Config(**entry["config"])
                if config.id != wanted:
                    raise AutotunerError(f"{wanted}: the settings in the plan file do not match the ID")
                return config, entry
    except OSError as error:
        raise AutotunerError(f"cannot read {path}: {error.strerror}") from error
    except (KeyError, TypeError, ValueError) as error:
        raise AutotunerError(f"{path} is not an autotuner plan") from error
    raise AutotunerError(f"{wanted} is not in this plan. Available: {', '.join(e['id'] for e in plan['candidates'])}")


def cmd_explain(args):
    if args.plan:
        config, entry = from_plan(args.plan, args.configuration)
        print(f"{config.id}: {config.label()}\nStatus: {entry['status']} (nothing was loaded for this plan; the basis of each value is shown)")
        for part in entry["parts"]:
            print(f"  {part['name']:<16} {show(part['mib']):>10}  {part['evidence']:<10} {part['note']}")
        for reason in entry["reasons"]:
            print(f"  - {reason}")
        return 0
    data = results.load_results(args.results)
    profile, config = results.config_by_id(data, args.configuration)
    header(data)
    print(f"\n{config.id} ({profile}): {config.label()}")
    for goal in optimizer.GOALS:
        decision = optimizer.recommend(data, optimizer.Workload(args.prompt, args.generate), policy_from(args, goal))
        score = next(s for s in decision.scores if s.name == profile)
        if not decision.chosen:
            print(f"  {goal}: no recommendation; {decision.reasons[0]}")
        elif score is decision.chosen:
            print(f"  {goal}: SELECTED")
            for reason in decision.reasons:
                print(f"    - {reason}")
        elif score.rejected:
            print(f"  {goal}: rejected; {score.rejected}")
        else:
            best = decision.chosen
            why = f"dominated by {score.dominated_by}" if score.dominated_by else "not dominated, but another one fits the goal better"
            print(f"  {goal}: not selected; {why}. Against {best.name}: latency {change(score.latency.mean, best.latency.mean)}, "
                  f"GPU memory {change(score.metrics['vram'].mean, best.metrics['vram'].mean)}")
    return 0


def cmd_export(args):
    if args.plan:
        config, entry = from_plan(args.plan, args.configuration)
        if entry["status"] != memory.FEASIBLE:
            raise AutotunerError(f"{config.id} is {entry['status']} and is not exported: {'; '.join(entry['reasons'])}")
        known = entry["parts"][0]["evidence"] == "measured"
        origin = f"memory measured in {entry['parts'][0]['note']}; compare speeds there" if known else "PREDICTED to fit; never measured"
    else:
        data = results.load_results(args.results)
        profile, config = results.config_by_id(data, args.configuration)
        if len({o.block for o in data.observations.get(profile, [])}) < 2:
            raise AutotunerError(f"{config.id} has fewer than two valid repetitions in {data.name} and is not exported")
        origin = f"{data.label.upper()} in {data.name}: {data.model_name}, driver {data.driver}"
    if args.format == "json":
        print(json.dumps({"id": config.id, "origin": origin, "engine_commit": candidates.ENGINE_COMMIT, "arguments": config.arguments()}, indent=1))
    else:
        print(f"# {config.id}: {origin}\n# llama.cpp {candidates.ENGINE_COMMIT}; replace MODEL.gguf\nllama-server --model MODEL.gguf {' '.join(config.arguments())}")
    return 0


def cmd_optimize(args):
    workload, policy = optimizer.Workload(args.prompt, args.generate), policy_from(args)
    if args.offline:
        if not args.results:
            raise AutotunerError("offline mode needs --results")
        data = results.load_results(args.results)
        header(data)
        full = optimizer.recommend(data, workload, policy)
        seen, dropped, used, exhaustive = benchmark.replay(data, workload, policy)
        short = optimizer.recommend(replace(data, observations={n: rows for n, rows in seen.items() if n not in dropped}), workload, policy)
        print(f"\nReplay of recorded data; nothing was run.\n  measurements used: {used} of {exhaustive}")
        for name, why in dropped.items():
            print(f"  dropped {name}: {why}")
        name = lambda d: d.chosen.name if d.chosen else d.status
        print(f"  bounded search selects {name(short)}; all data selects {name(full)}")
        print("  This shows the saving on this small dataset only. It is not evidence for other datasets.")
        return 0 if short.chosen else 3
    if args.authorize != benchmark.AUTHORIZATION:
        raise AutotunerError(f'refused: --live loads a model and uses the GPU. The owner must pass --authorize "{benchmark.AUTHORIZATION}"')
    if not args.model or not args.context or not args.out:
        raise AutotunerError("live mode needs --model, --context and --out")
    if policy.goal == "low-memory":
        args.partial_offload = True
    target, machine = model.load_model(args.model), read_hardware(args)
    path = Path(args.model) if Path(args.model).is_file() else model.ollama_blob(args.model)
    if path is None or path.suffix == ".json":
        raise AutotunerError("live mode needs the model file itself, not saved metadata")
    chosen = [(c, a) for c, a in make_plan(args, target, machine) if a.status == memory.FEASIBLE]
    if len(chosen) > args.max_candidates:
        print(f"not measured because of --max-candidates {args.max_candidates}: {', '.join(c.id for c, _ in chosen[args.max_candidates:])}")
    data, dropped, used = benchmark.live(chosen[:args.max_candidates], target, path, machine, workload, policy, args.out, args.authorize, args.blocks, args.max_minutes)
    header(data)
    print(f"measurements: {used}; dropped: {dropped or 'none'}")
    decision = optimizer.recommend(data, workload, policy)
    print_decision(decision, data)
    return 0 if decision.chosen else 3


def parser():
    top = argparse.ArgumentParser(prog="autotuner", description="Explainable llama.cpp configuration selection. Offline unless `optimize --live` is authorized.")
    top.add_argument("--version", action="version", version=__version__)
    commands = top.add_subparsers(dest="command", required=True)

    def add(name, run, text, *groups):
        p = commands.add_parser(name, help=text, description=text)
        p.set_defaults(run=run)
        if "hardware" in groups:
            p.add_argument("--hardware", help="saved hardware description; plan and inspect otherwise read this machine")
            p.add_argument("--vram-limit", type=float, metavar="MIB")
            p.add_argument("--min-free-ram", type=float, metavar="MIB")
            p.add_argument("--used-vram", type=float, metavar="MIB", help="GPU memory used by other programs")
        if "generation" in groups:
            p.add_argument("--allow-kv-quantization", action="store_true", help="may change model output")
            p.add_argument("--partial-offload", action="store_true")
        if "workload" in groups:
            p.add_argument("--prompt", type=int, default=512, help="prompt tokens")
        if "policy" in groups:
            p.add_argument("--generate", type=int, default=128, help="generated tokens")
            p.add_argument("--speed-margin", type=float, default=0.10)
            p.add_argument("--memory-margin", type=float, default=0.05)
            p.add_argument("--memory-weight", type=float, default=0.5, help="balanced goal: 0 is speed only, 1 is memory only")
            p.add_argument("--min-decode", type=float, default=0.0, metavar="TOK/S")
        if "goal" in groups:
            p.add_argument("--goal", choices=optimizer.GOALS, default="balanced")
        if "source" in groups:
            p.add_argument("--configuration", required=True, help="configuration ID, or a profile name with --results")
            source = p.add_mutually_exclusive_group(required=True)
            source.add_argument("--results")
            source.add_argument("--plan")
        return p

    p = add("inspect", cmd_inspect, "show hardware, model metadata and recorded results", "hardware")
    p.add_argument("--model")
    p.add_argument("--save-hardware")
    p.add_argument("--save-model")
    p = add("plan", cmd_plan, "generate candidates and predict whether they fit", "hardware", "generation")
    p.add_argument("--model", required=True)
    p.add_argument("--context", type=int, required=True, help="required context; never reduced")
    p.add_argument("--out")
    p = add("compare", cmd_compare, "compare configurations within recorded results", "policy")
    p.add_argument("--results", nargs="+", required=True)
    p = add("recommend", cmd_recommend, "recommend a measured configuration", "hardware", "workload", "policy", "goal")
    p.add_argument("--results", required=True)
    p.add_argument("--out")
    add("explain", cmd_explain, "explain one configuration", "source", "workload", "policy")
    p = add("export", cmd_export, "print llama-server settings", "source")
    p.add_argument("--format", choices=("args", "json"), default="args")
    p = add("optimize", cmd_optimize, "bounded search: --offline replays results, --live uses the GPU", "hardware", "generation", "workload", "policy", "goal")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--offline", action="store_true")
    mode.add_argument("--live", action="store_true")
    p.add_argument("--results")
    p.add_argument("--model")
    p.add_argument("--context", type=int)
    p.add_argument("--out")
    p.add_argument("--authorize", default="")
    p.add_argument("--max-candidates", type=int, default=4)
    p.add_argument("--blocks", type=int, default=3)
    p.add_argument("--max-minutes", type=int, default=30)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except AutotunerError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2
