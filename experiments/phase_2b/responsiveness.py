"""How much of a rise in external memory use shows up as a fall in a reported value?

    responsiveness = (F0 - F) / (E - E0)

E is measured adapter dedicated use, F the reported value (for example the Vulkan heap
budget), 0 the baseline of the same cycle; all in bytes. 1 means the fall equals the rise,
0 means no reaction, a negative value means F moved up while external use rose. This is a
descriptive ratio of two changes. It is not a correlation: a value that falls by 1 MiB for
every GiB correlates perfectly and has a responsiveness of 0.001.
"""

from statistics import median

from telemetry import MIB

MIN_RISE = 256 * MIB     # below this the ratio is not computed
NOISE_FACTOR = 4         # the rise must also exceed 4 x the noise of both series
SETTLED = 32 * MIB       # allowed movement within the second half of a level
ALLOCATION_SEEN = 0.8    # the counter must show at least this part of the requested memory
STEP_DIFFERENCE = 0.6    # incremental ratios further apart than this are called nonlinear


def spread(values):
    return max(values) - min(values) if values else 0


def tail(values):
    return values[len(values) // 2:]


def ratio(fall, rise, noise):
    """(value, reason it is missing). Never divides by a rise that noise could explain."""
    needed = max(MIN_RISE, NOISE_FACTOR * noise)
    if abs(rise) < needed:
        return None, f"change of external use {rise / MIB:.0f} MiB is below the required {needed / MIB:.0f} MiB"
    return fall / rise, None


def summarize_level(rows, series):
    """rows: readings of one level in time order, each {"since_s", "external", <series>}."""
    result = {"phase": rows[0]["phase"], "requested": rows[0]["requested"], "missing": 0,
              "external": None, "reported": None, "settled": None, "reaction_s": None, "spread": {}}
    good = [r for r in rows if r["external"] is not None and r.get(series) is not None]
    result["missing"] = sum(series in r for r in rows) - len(good)
    if len(good) < 2:
        return result
    for key, name in (("external", "external"), ("reported", series)):
        values = tail([r[name] for r in good])
        result[key], result["spread"][key] = median(values), spread(values)
    result["settled"] = max(result["spread"].values()) <= SETTLED
    # First time after which the reported value stays close to its final level.
    late = [r["since_s"] for r in good if abs(r[series] - result["reported"]) > SETTLED]
    result["reaction_s"] = next((r["since_s"] for r in good if not late or r["since_s"] > late[-1]), None)
    return result


def analyze_cycle(levels):
    """levels: summaries in time order; the first one is the baseline."""
    base, points, warnings = levels[0], [], []
    if base["external"] is None or base["phase"] != "baseline":
        return {"points": [], "release": [], "largest": None, "nonlinear": None, "warnings": ["no valid baseline"]}
    noise = sum(base["spread"].values())
    for level in levels[1:]:
        point = {k: level[k] for k in ("phase", "requested", "settled", "reaction_s", "missing")}
        point.update(rise=None, fall=None, responsiveness=None, uncertainty=None, valid=False, reason=None)
        points.append(point)
        if level["external"] is None:
            point["reason"] = "missing readings"
            continue
        rise, fall = level["external"] - base["external"], base["reported"] - level["reported"]
        here = max(noise, sum(level["spread"].values()))
        point.update(rise=rise, fall=fall)
        point["responsiveness"], point["reason"] = ratio(fall, rise, here)
        if point["responsiveness"] is not None:
            point["uncertainty"] = here * (1 + abs(point["responsiveness"])) / abs(rise)
        if rise < ALLOCATION_SEEN * level["requested"]:
            point["reason"] = "the counter does not show the requested memory"
        elif not level["settled"]:
            point["reason"] = "values were still moving"
        point["valid"] = point["reason"] is None
        if level["missing"]:
            warnings.append(f"{level['missing']} missing reading(s) at {level['phase']} {level['requested'] / MIB:.0f} MiB")

    up = [p for p in points if p["phase"] == "up" and p["valid"]]
    chain = [{"rise": 0, "fall": 0}, *up]
    steps = [(b["fall"] - a["fall"]) / (b["rise"] - a["rise"]) for a, b in zip(chain, chain[1:]) if b["rise"] - a["rise"] >= max(MIN_RISE, NOISE_FACTOR * noise)]
    release = []
    if up:  # measured from the peak, because a release may follow another path
        peak = up[-1]
        for p in points:
            if p["phase"] in ("down", "recovery") and p["fall"] is not None and p["settled"]:
                r, reason = ratio(peak["fall"] - p["fall"], peak["rise"] - p["rise"], noise)
                release.append({"requested": p["requested"], "responsiveness": r, "reason": reason})
    return {"points": points, "release": release, "largest": max(up, key=lambda p: p["requested"], default=None),
            "incremental": steps, "nonlinear": len(steps) > 1 and max(steps) - min(steps) > STEP_DIFFERENCE, "warnings": warnings}


def registered_outcome(cycles):
    """The rule of PHASE_2A_EVALUATION_PLAN.md, applied literally and unchanged."""
    values = [c["largest"]["responsiveness"] for c in cycles if c["largest"]]
    if not values or len(values) < len(cycles):
        return "no result: a repetition has no valid step"
    if all(v >= 0.8 for v in values):
        return "responsive (>= 0.8)"
    if all(v <= 0.2 for v in values):
        return "not responsive (<= 0.2)"
    if all(0.2 < v < 0.8 for v in values):
        return "partial (0.2 to 0.8)"
    return "not defined by the plan: repetitions disagree"


def guarded_outcome(cycles, repetitions):
    """Primary rule, chosen by the owner before any measurement (D-032, D-033)."""
    if len(cycles) < repetitions or any(not c["largest"] for c in cycles):
        return "INCONCLUSIVE: incomplete"
    if len({c["largest"]["requested"] for c in cycles}) > 1:
        return "INCONCLUSIVE: repetitions ended at different steps"
    lows = [c["largest"]["responsiveness"] - c["largest"]["uncertainty"] for c in cycles]
    highs = [c["largest"]["responsiveness"] + c["largest"]["uncertainty"] for c in cycles]
    if any(h < 0 for h in highs) or any(low > 1.2 for low in lows):
        return "ANOMALOUS: the reported value moved in an unexpected way"
    if all(c["nonlinear"] for c in cycles):
        return "NONLINEAR"
    if any(c["nonlinear"] for c in cycles):
        return "INCONCLUSIVE: repetitions disagree about the shape of the response"
    if all(low >= 0.8 for low in lows):
        return "RESPONSIVE"
    if all(h <= 0.2 for h in highs):
        return "NOT RESPONSIVE IN THE TESTED RANGE"
    if all(low > 0.2 for low in lows) and all(h < 0.8 for h in highs):
        return "PARTIAL"
    return "INCONCLUSIVE: noise or repetitions cross a threshold"


def analyze(rows, series, repetitions):
    """rows: flat, time-ordered measurement rows of one run, for one reported series."""
    cycles = []
    for number in sorted({r["cycle"] for r in rows}):
        groups = []
        for row in (r for r in rows if r["cycle"] == number):
            if not groups or (groups[-1][0]["phase"], groups[-1][0]["requested"]) != (row["phase"], row["requested"]):
                groups.append([])
            groups[-1].append(row)
        cycles.append({"cycle": number, **analyze_cycle([summarize_level(g, series) for g in groups])})
    return {"series": series, "cycles": cycles, "registered_outcome": registered_outcome(cycles),
            "guarded_outcome": guarded_outcome(cycles, repetitions)}
