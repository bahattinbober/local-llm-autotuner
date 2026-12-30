"""Choice between measured configurations.

1. Evidence: a configuration needs enough repetitions at the workload depth.
2. Constraints: memory limit, minimum decode speed.
3. Pareto filter: drop a configuration if another one is at least as good in every
   objective and clearly better in one.
4. Goal: a documented rule picks one of the rest.

"Clearly better" means: all repetitions agree and the means differ by the practical margin.
"""

from dataclasses import dataclass, field
from math import exp, log
from statistics import fmean

from autotuner import AutotunerError

GOALS = ("speed", "low-memory", "balanced")
# name -> (unit, higher is better). Latency follows from both speeds, so it is not a separate
# Pareto objective; counting it again would give speed two votes.
OBJECTIVES = {"decode": ("tokens/s", True), "prefill": ("tokens/s", True), "vram": ("MiB", False)}


@dataclass(frozen=True)
class Policy:
    goal: str = "balanced"
    speed_margin: float = 0.10    # practical margin fixed before Phase 1A
    memory_margin: float = 0.05   # differences below 5% are not worth a slower configuration
    memory_weight: float = 0.5    # balanced goal only
    min_repetitions: int = 2
    min_decode_tps: float = 0.0

    def __post_init__(self):
        if self.goal not in GOALS:
            raise AutotunerError(f"unknown goal {self.goal!r}; choose one of {', '.join(GOALS)}")
        if not 0 <= self.memory_weight <= 1 or not 0 <= self.speed_margin < 1 or not 0 <= self.memory_margin < 1 or self.min_repetitions < 1:
            raise AutotunerError("policy values are out of range")


@dataclass(frozen=True)
class Workload:
    prompt_tokens: int
    generated_tokens: int = 256


@dataclass(frozen=True)
class Range:
    low: float
    mean: float
    high: float
    n: int


@dataclass
class Score:
    name: str
    config: object
    metrics: dict = field(default_factory=dict)  # objective -> Range
    latency: Range | None = None                 # seconds, derived from the measured speeds
    rejected: str | None = None
    dominated_by: str | None = None


@dataclass
class Decision:
    status: str                    # RECOMMENDED or INSUFFICIENT_EVIDENCE
    chosen: Score | None
    scores: list
    depth: int | None
    policy: Policy
    workload: Workload
    reasons: list


def spread(values):
    return Range(min(values), fmean(values), max(values), len(values))


def summarize(dataset, workload, policy):
    """One Score per configuration at the smallest measured depth that covers the prompt."""
    depths = sorted({o.depth for rows in dataset.observations.values() for o in rows})
    depth = next((d for d in depths if d >= workload.prompt_tokens), None)
    scores = []
    for name, config in dataset.configs.items():
        score = Score(name, config)
        scores.append(score)
        rows = dataset.observations.get(name, [])
        here = [o for o in rows if o.depth == depth]
        if len({o.block for o in here}) < policy.min_repetitions:
            score.rejected = f"insufficient evidence: {len(here)} valid repetition(s) at the needed depth, {policy.min_repetitions} required"
            continue
        peaks = [o.vram_mib for o in rows if o.vram_mib is not None]
        if not peaks:
            score.rejected = "insufficient evidence: GPU memory was not measured"
            continue
        # Highest peak of each block over all depths: memory must be available for the worst case.
        by_block = {b: max(o.vram_mib for o in rows if o.block == b and o.vram_mib is not None)
                    for b in {o.block for o in rows if o.vram_mib is not None}}
        score.metrics = {"decode": spread([o.decode_tps for o in here]), "prefill": spread([o.prefill_tps for o in here]), "vram": spread(list(by_block.values()))}
        steps = max(0, workload.generated_tokens - 1)  # the first token comes from the prefill
        score.latency = spread([workload.prompt_tokens / o.prefill_tps + steps / o.decode_tps for o in here])
        if score.metrics["decode"].low < policy.min_decode_tps:
            score.rejected = f"decode speed {score.metrics['decode'].low:.1f} is below the required {policy.min_decode_tps:.1f} tokens/s"
    return depth, scores


def clearly_better(a, b, higher, margin):
    """Every repetition of a beats every repetition of b, and the means differ by the margin."""
    if not higher:
        return a.high < b.low and a.mean <= b.mean * (1 - margin)
    return a.low > b.high and a.mean >= b.mean * (1 + margin)


def dominates(a, b, policy):
    """At least as good on average everywhere, clearly better somewhere. Cannot form cycles."""
    clear = False
    for name, (_, higher) in OBJECTIVES.items():
        x, y = a.metrics[name], b.metrics[name]
        if (x.mean < y.mean) if higher else (x.mean > y.mean):
            return False
        clear |= clearly_better(x, y, higher, policy.memory_margin if name == "vram" else policy.speed_margin)
    return clear


def pareto(scores, policy):
    usable = [s for s in scores if not s.rejected]
    for s in usable:
        s.dominated_by = next((o.name for o in usable if o is not s and dominates(o, s, policy)), None)
    return [s for s in usable if not s.dominated_by]


def choose(front, policy):
    """(score, reasons). The best in the goal's own objective wins, unless a practically equal
    one is clearly better in the other objective."""
    fastest = min(front, key=lambda s: s.latency.mean)
    smallest = min(front, key=lambda s: s.metrics["vram"].mean)
    if policy.goal == "speed":
        close = [s for s in front if s.latency.mean <= fastest.latency.mean * (1 + policy.speed_margin)
                 and s.metrics["vram"].mean <= fastest.metrics["vram"].mean * (1 - policy.memory_margin)]
        best = min(close, key=lambda s: s.metrics["vram"].mean, default=fastest)
        reasons = [f"goal speed: lowest latency is {fastest.latency.mean:.2f} s ({fastest.name})"]
        if close:
            reasons.append(f"{best.name} is within {policy.speed_margin:.0%} of it and needs clearly less GPU memory")
        return best, reasons
    if policy.goal == "low-memory":
        close = [s for s in front if s.metrics["vram"].mean <= smallest.metrics["vram"].mean * (1 + policy.memory_margin)
                 and s.latency.mean <= smallest.latency.mean * (1 - policy.speed_margin)]
        best = min(close, key=lambda s: s.latency.mean, default=smallest)
        reasons = [f"goal low-memory: smallest GPU memory is {smallest.metrics['vram'].mean:.0f} MiB ({smallest.name})"]
        if close:
            reasons.append(f"{best.name} is within {policy.memory_margin:.0%} of it and clearly faster")
        if best.latency.mean > fastest.latency.mean * (1 + policy.speed_margin):
            reasons.append(f"cost: {best.latency.mean / fastest.latency.mean:.1f} times the latency of {fastest.name}. Use --min-decode to set a floor")
        return best, reasons
    w = policy.memory_weight

    def utility(s):
        return exp((1 - w) * log(fastest.latency.mean / s.latency.mean) + w * log(smallest.metrics["vram"].mean / s.metrics["vram"].mean))

    best = max(front, key=lambda s: (utility(s), -s.latency.mean))
    listing = ", ".join(f"{s.name} {utility(s):.3f}" for s in sorted(front, key=utility, reverse=True))
    return best, [f"goal balanced: (best latency / latency)^{1 - w:g} x (least memory / memory)^{w:g}; 1 is ideal: {listing}"]


def recommend(dataset, workload, policy, limit=None):
    """`limit`: function(Score) -> reason for rejection or None, for example memory."""
    if workload.prompt_tokens < 1 or workload.generated_tokens < 1:
        raise AutotunerError("prompt and generated tokens must be positive")
    depth, scores = summarize(dataset, workload, policy)

    def none(reason):
        return Decision("INSUFFICIENT_EVIDENCE", None, scores, depth, policy, workload, [reason])

    need = workload.prompt_tokens + workload.generated_tokens
    if need > dataset.context:
        return none(f"the workload needs a context of {need}, but {dataset.name} was measured with {dataset.context}")
    if not dataset.observations:
        return none(f"{dataset.name} contains no valid measurement (status: {dataset.status})")
    if depth is None:
        return none(f"no measurement at a depth of {workload.prompt_tokens} tokens or more")
    if limit:
        for s in scores:
            s.rejected = s.rejected or limit(s)
    front = pareto(scores, policy)
    if not front:
        return none("no configuration has enough evidence and meets every constraint")
    best, reasons = choose(front, policy)
    others = [s for s in front if s is not best]
    if others and all(not clearly_better(best.latency, s.latency, False, policy.speed_margin) and not clearly_better(s.latency, best.latency, False, policy.speed_margin)
                      and not clearly_better(best.metrics["vram"], s.metrics["vram"], False, policy.memory_margin) for s in others):
        reasons.append("the remaining configurations are practically equal; this choice is a tie-break, not a measured improvement")
    return Decision("RECOMMENDED", best, scores, depth, policy, workload, reasons)


def race(names, measure, workload, policy, blocks, duplicates=None):
    """Bounded search: measure all once, then repeat only configurations that can still win.

    `measure(names, block)` returns {name: Observation at the workload depth}; a missing name failed.
    A configuration is dropped after round one only if another one is at least as good in every
    objective and better by twice the margin in one, because a single value is weak evidence.
    `duplicates(names)` may return {name: reason} after round one, for configurations that turned
    out to be the same.
    Returns (observations, dropped, number of measurements).
    """
    if not blocks:
        raise AutotunerError("at least one block is needed")
    seen, dropped, used = {n: [] for n in names}, {}, 0
    for index, block in enumerate(blocks):
        order = [n for n in names if n not in dropped]
        order = order if index % 2 == 0 else order[::-1]  # reversed order balances drift
        if not order:
            break
        used += len(order)
        results = measure(order, block)
        for name in order:
            result = results.get(name)
            if result is None or result.vram_mib is None:
                dropped[name] = "measurement failed"
            else:
                seen[name].append(result)
        if index == 0:
            if duplicates:
                dropped.update(duplicates([n for n in order if n not in dropped]))
            first = {n: seen[n][0] for n in order if n not in dropped}
            strict = lambda a, b: (a.decode_tps >= b.decode_tps and a.prefill_tps >= b.prefill_tps and a.vram_mib <= b.vram_mib and (
                a.decode_tps >= b.decode_tps * (1 + 2 * policy.speed_margin) or a.prefill_tps >= b.prefill_tps * (1 + 2 * policy.speed_margin)
                or a.vram_mib <= b.vram_mib * (1 - 2 * policy.memory_margin)))
            for n, value in first.items():
                winner = next((o for o, v in first.items() if o != n and strict(v, value)), None)
                if winner:
                    dropped[n] = f"clearly worse than {winner} in the first round"
    return seen, dropped, used
