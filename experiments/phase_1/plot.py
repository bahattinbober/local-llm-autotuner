"""Draw the measured charts as one static SVG from measured rows. Standard library only.

    python plot.py raw/<run>
"""

import json
import sys
from pathlib import Path

COLORS = ["#257de0", "#f47230", "#00b894"]
# Text and x-axis range per experiment, chosen by its profile names.
STYLES = [
    {
        "names": {"A": "A: engine defaults", "B": "B: flash attention off", "C": "C: 24 of 37 layers on GPU"},
        "title": "Three llama-server profiles by populated context depth",
        "subtitle": "Measured, Qwen3 4B Q4_K_M, RX 9060 XT, Vulkan. Dots: the two runs. Lines: their mean. Capacity fixed at 8448 tokens.",
        "max_depth": 8192,
    },
    {
        "names": {"U128": "U128: microbatch 128", "U256": "U256: microbatch 256", "U512": "U512: microbatch 512"},
        "title": "Three microbatch sizes by populated context depth",
        "subtitle": "Measured, Qwen3 8B Q4_K_M, RX 9060 XT, Vulkan. Dots: the three runs. Lines: their mean. Capacity fixed at 2304 tokens.",
        "max_depth": 2048,
    },
]
PANELS = [
    ("Decode speed (tokens/s)", 120, lambda r: r["metrics"]["decode_tps"], "{:.0f}"),
    ("Prefill speed (tokens/s, whole prompt)", 3000, lambda r: r["metrics"]["prefill_tps"], "{:.0f}"),
    ("Engine time per request (s)", 20, lambda r: r["metrics"]["engine_total_ms"] / 1000, "{:.1f}"),
    ("Peak dedicated GPU memory, our process (GiB)", 6, lambda r: r["telemetry"]["peak_vram_process_gib"], "{:.2f}"),
]
WIDTH, HEIGHT, PLOT_W, PLOT_H = 980, 720, 340, 210


def spread(positions, gap=14):
    """Move label positions apart so that no two are closer than `gap` pixels."""
    placed = {}
    for key, y in sorted(positions.items(), key=lambda item: item[1]):
        placed[key] = max(y, max(placed.values()) + gap) if placed else y
    return placed


def draw(rows):
    depths = sorted({r["depth"] for r in rows})
    profiles = {r["profile"] for r in rows}
    style = next(s for s in STYLES if profiles <= set(s["names"]))
    colors = dict(zip(style["names"], COLORS))
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" font-family="Segoe UI, Arial, sans-serif" font-size="12" fill="#666666">',
        f'<rect width="{WIDTH}" height="{HEIGHT}" fill="#ffffff"/>',
        f'<text x="40" y="30" font-size="17" font-weight="600" fill="#191919">{style["title"]}</text>',
        f'<text x="40" y="50">{style["subtitle"]}</text>',
    ]
    for i, (key, name) in enumerate(style["names"].items()):
        x = 45 + i * 210
        out.append(f'<circle cx="{x}" cy="73" r="5" fill="{colors[key]}"/><text x="{x + 11}" y="77" fill="#191919">{name}</text>')
    for i, (title, top, value, form) in enumerate(PANELS):
        left, up = 80 + (i % 2) * 470, 130 + (i // 2) * 300
        px = lambda d: left + PLOT_W * d / style["max_depth"]
        py = lambda v: up + PLOT_H * (1 - v / top)
        out.append(f'<text x="{left - 35}" y="{up - 16}" font-size="13" font-weight="600" fill="#191919">{title}</text>')
        for step in range(5):
            tick = top * step / 4
            stroke = "#c2c2c2" if step == 0 else "#e7e7e7"
            out.append(f'<line x1="{left}" x2="{left + PLOT_W}" y1="{py(tick):.1f}" y2="{py(tick):.1f}" stroke="{stroke}"/>')
            out.append(f'<text x="{left - 8}" y="{py(tick) + 4:.1f}" text-anchor="end">{tick:g}</text>')
        for d in depths:
            out.append(f'<text x="{px(d):.1f}" y="{up + PLOT_H + 18}" text-anchor="middle">{d}</text>')
        out.append(f'<text x="{left + PLOT_W / 2}" y="{up + PLOT_H + 36}" text-anchor="middle">Prompt tokens in context</text>')
        ends = {}
        for key, color in colors.items():
            cells = {d: [value(r) for r in rows if r["profile"] == key and r["depth"] == d] for d in depths}
            cells = {d: [v for v in vs if v is not None] for d, vs in cells.items()}
            means = [(d, sum(vs) / len(vs)) for d, vs in cells.items() if vs]
            points = " ".join(f"{px(d):.1f},{py(v):.1f}" for d, v in means)
            out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2" stroke-linejoin="round"/>')
            for d, vs in cells.items():
                out += [f'<circle cx="{px(d):.1f}" cy="{py(v):.1f}" r="4" fill="{color}" stroke="#ffffff" stroke-width="2" paint-order="stroke"/>' for v in vs]
            ends[key] = means[-1]
        labels = spread({key: py(v) + 4 for key, (_, v) in ends.items()})
        for key, (d, v) in ends.items():
            out.append(f'<text x="{px(d) + 10:.1f}" y="{labels[key]:.1f}" fill="#191919">{key} {form.format(v)}</text>')
    return "\n".join(out + ["</svg>\n"])


if __name__ == "__main__":
    run = Path(sys.argv[1])
    data = [json.loads(line) for line in (run / "results.jsonl").read_text("utf-8").splitlines()]
    target = run.resolve().parent.parent / "plots" / f"{run.name}.svg"
    target.parent.mkdir(exist_ok=True)
    target.write_text(draw([r for r in data if r["kind"] == "measured" and r["valid"]]), "utf-8")
    print(target)
