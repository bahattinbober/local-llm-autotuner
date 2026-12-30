"""Pre-registered analysis. Written before the 1A measurements.

Added for 1B, before any 1B measurement: `min_blocks`, and a drift check over all
blocks instead of only the first and last. With two blocks both give the 1A result.
"""

import statistics
from itertools import combinations

# metric name -> True when a higher value is better
METRICS = {"prefill_tps": True, "decode_tps": True, "engine_total_ms": False}


def advantage(a, b, higher_is_better=True):
    """Signed relative advantage of a over b; +0.10 means a is 10% better."""
    if not higher_is_better:
        a, b = 1 / a, 1 / b
    return (a - b) / min(a, b)


def describe(values):
    result = {
        "n": len(values), "mean": statistics.fmean(values), "median": statistics.median(values),
        "min": min(values), "max": max(values), "stdev": None, "cv": None,
    }
    if len(values) > 1:
        result["stdev"] = statistics.stdev(values)
        result["cv"] = result["stdev"] / result["mean"]
    return result


def cliff_ratio(depths, times):
    """Observed last time divided by the line through the two depths before it."""
    (d0, d1, d2), (t0, t1, t2) = depths[-3:], times[-3:]
    predicted = t1 + (t1 - t0) / (d1 - d0) * (d2 - d1)
    return t2 / predicted if predicted > 0 else None


def analyze(rows, settings):
    measured = [r for r in rows if r["kind"] == "measured"]
    valid = [r for r in measured if r["valid"]]
    depths = sorted({r["depth"] for r in valid})
    profiles = sorted({r["profile"] for r in valid})
    blocks = sorted({r["block"] for r in valid})
    margin, min_blocks = settings["practical_margin"], settings.get("min_blocks", 2)
    result = {
        "measured": len(measured),
        "valid": len(valid),
        "invalid": [r for r in measured if not r["valid"]],
        "interference": [[r["block"], r["profile"], r["depth"]] for r in measured if r.get("interference") is not False],
        "metrics": {},
    }
    for metric, higher in METRICS.items():
        cell = {(r["block"], r["profile"], r["depth"]): r["metrics"][metric] for r in valid}

        def values(profile, depth):
            return [cell[b, profile, depth] for b in blocks if (b, profile, depth) in cell]

        summary = {p: {d: describe(values(p, d)) for d in depths if values(p, d)} for p in profiles}
        ranking = {
            d: sorted((p for p in profiles if d in summary[p]), key=lambda p: summary[p][d]["mean"], reverse=higher)
            for d in depths
        }
        entry = {"summary": summary, "ranking": ranking, "pairs": [], "cliffs": {}, "regret": None}

        if len(depths) >= 2:
            low, high = depths[0], depths[-1]
            for a, b in combinations(profiles, 2):
                keys = [[(k, p, d) for p in (a, b) for d in (low, high)] for k in blocks]
                if not all(key in cell for group in keys for key in group):
                    continue
                shallow = [advantage(cell[k, a, low], cell[k, b, low], higher) for k in blocks]
                deep = [advantage(cell[k, a, high], cell[k, b, high], higher) for k in blocks]
                clear = all(abs(x) >= margin for x in shallow + deep)
                consistent = len({x > 0 for x in shallow}) == 1 and len({x > 0 for x in deep}) == 1
                flipped = (shallow[0] > 0) != (deep[0] > 0)
                entry["pairs"].append({
                    "a": a, "b": b, "shallow": shallow, "deep": deep,
                    "candidate_reversal": len(blocks) >= min_blocks and clear and consistent and flipped,
                })
            if ranking[low] and ranking[high] and ranking[low][0] in ranking[high]:
                chosen, best = ranking[low][0], ranking[high][0]
                x, y = summary[chosen][high]["mean"], summary[best][high]["mean"]
                entry["regret"] = {"chosen": chosen, "best": best, "value": 1 - (x / y if higher else y / x)}

        if len(depths) >= 3 and metric != "engine_total_ms":
            for p in profiles:
                ratios = [
                    cliff_ratio(depths, [1 / cell[k, p, d] for d in depths])
                    for k in blocks if all((k, p, d) in cell for d in depths)
                ]
                entry["cliffs"][p] = {
                    "ratios": ratios,
                    "candidate_cliff": len(ratios) >= min_blocks and all(r and r >= settings["cliff_ratio"] for r in ratios),
                }

        if len(blocks) >= 2:
            first, last = blocks[0], blocks[-1]
            entry["drift"] = {
                f"{p}@{d}": advantage(cell[last, p, d], cell[first, p, d], higher)
                for p in profiles for d in depths if (first, p, d) in cell and (last, p, d) in cell
            }
            spread = {f"{p}@{d}": max(values(p, d)) / min(values(p, d)) - 1
                      for p in profiles for d in depths if len(values(p, d)) >= 2}
            if len(blocks) > 2:
                entry["spread"] = spread
            entry["drift_exceeded"] = [k for k, v in spread.items() if v > settings["max_drift"]]
        result["metrics"][metric] = entry
    return result
