#!/usr/bin/env python3
"""Draw the two README charts from the published per-trial results.

Standard library only. Reads results/2026-12-08/trials.jsonl and
results/2026-12-08-workbench-ensembles/trials.jsonl, keeps the cases shared by
the five architectures (300 TaskBench, 300 MuSiQue-Ans, 317 WorkBench) and
writes:

- results/2026-12-08/performance-cout-latence.svg
- results/2026-12-08/exactitude-consommation.svg

Usage: python3 scripts/plot_results.py
"""

import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results" / "2026-12-08"
SOURCES = [
    ROOT / "results" / "2026-12-08" / "trials.jsonl",
    ROOT / "results" / "2026-12-08-workbench-ensembles" / "trials.jsonl",
]
ARCHS = ["solo", "loop", "swarm", "vote", "verifier"]
LABEL = {"solo": "Solo", "loop": "Loop", "swarm": "Swarm", "vote": "Vote", "verifier": "Verifier"}
DATASETS = [("taskbench", "TaskBench"), ("musique-ans", "MuSiQue-Ans"), ("workbench", "WorkBench")]

INK, TEAL, GREY, GRID, AXIS, MUTED = "#20354a", "#006d72", "#536477", "#d9e2e8", "#788997", "#475b70"
FONT = "DejaVu Sans, sans-serif"
HALO = "paint-order:stroke;stroke:white;stroke-width:4px;stroke-linejoin:round"


def load():
    rows = []
    for path in SOURCES:
        with path.open() as handle:
            rows += [json.loads(line) for line in handle]
    # WorkBench: only the tasks where the evening run also evaluated Loop, Vote and Swarm.
    shared = {r["case"] for r in rows if r["dataset"] == "workbench" and r["condition"] == "swarm"}
    return [r for r in rows if r["dataset"] != "workbench" or r["case"] in shared]


def p95(values):
    values = sorted(values)
    if not values:
        return None
    k = (len(values) - 1) * 0.95
    lo, hi = math.floor(k), math.ceil(k)
    return values[lo] + (values[hi] - values[lo]) * (k - lo)


def tokens(rows):
    return sum(r["input_tokens"] + r["output_tokens"] for r in rows)


def stats(rows, datasets):
    out = {}
    for arch in ARCHS:
        sel = [r for r in rows if r["condition"] == arch and r["dataset"] in datasets]
        # Offline vote on the static sets has no latency of its own.
        timed = [r["duration_ms"] for r in sel if not (arch == "vote" and r["dataset"] != "workbench")]
        out[arch] = {
            "cases": len(sel),
            "exact": sum(bool(r["correct"]) for r in sel),
            "per_dataset": {d: tokens([r for r in sel if r["dataset"] == d]) for d in datasets},
            "p95_s": p95(timed) / 1000 if len(timed) == len(sel) else None,
        }
    for arch in ARCHS:
        s = out[arch]
        s["accuracy"] = 100 * s["exact"] / s["cases"]
        # Equal weight per dataset: mean of the per-dataset multiples of Solo.
        s["cost"] = sum(s["per_dataset"][d] / out["solo"]["per_dataset"][d] for d in datasets) / len(datasets)
    return out


def pareto(points):
    front = []
    for a, (x, y) in points.items():
        dominated = any(
            (x2 <= x and y2 >= y) and (x2 < x or y2 > y) for b, (x2, y2) in points.items() if b != a
        )
        if not dominated:
            front.append(a)
    return sorted(front, key=lambda a: points[a][0])


def fr(value, digits=1):
    return f"{value:.{digits}f}".replace(".", ",")


def diamond(x, y, r=5.5):
    return f'<path d="M {x:.2f} {y - r:.2f} l {r} {r} {-r} {r} {-r} {-r} Z" fill="white" stroke="{GREY}" stroke-width="2"/>'


def dot(x, y, r=6):
    return f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{TEAL}" stroke="white" stroke-width="1.5"/>'


def text(x, y, body, size, anchor="start", fill=None, extra=""):
    color = f' fill="{fill}"' if fill else ""
    return f'<text x="{x:.2f}" y="{y:.2f}" text-anchor="{anchor}" font-size="{size}"{color}{extra}>{body}</text>'


# Label offsets (dx, dy, anchor) chosen so that labels never overlap a point.
GLOBAL_LABELS = {
    "solo": (12, -9, "start"),
    "loop": (-12, -9, "end"),
    "verifier": (12, 12, "start"),
    "vote": (12, -9, "start"),
    "swarm": (-12, -9, "end"),
}
PANEL_LABELS = {
    "taskbench": {
        "solo": (8, 13, "start"), "loop": (8, -10, "start"), "swarm": (-8, -10, "end"),
        "verifier": (8, -4, "start"), "vote": (10, 6, "start"),
    },
    "musique-ans": {
        "solo": (8, 13, "start"), "loop": (8, -10, "start"), "swarm": (-8, -4, "end"),
        "verifier": (8, -4, "start"), "vote": (8, -4, "start"),
    },
    "workbench": {
        "solo": (-10, 5, "end"), "loop": (10, 5, "start"), "swarm": (-8, -10, "end"),
        "verifier": (9, 18, "start"), "vote": (-8, -10, "end"),
    },
}


def global_chart(s, cases):
    width, height = 900, 350
    left, right, top, bottom = 85, 840, 40, 270
    ys = [v["accuracy"] for v in s.values()]
    y0, y1 = math.floor(min(ys)) - 1, math.ceil(max(ys)) + 1
    x0, x1 = 0.85, 4.85
    sx = lambda c: left + (c - x0) / (x1 - x0) * (right - left)
    sy = lambda a: bottom - (a - y0) / (y1 - y0) * (bottom - top)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="titre description">',
        f'<title id="titre">Exactitude, consommation et latence sur les {cases} cas communs</title>',
        '<desc id="description">Chaque point regroupe TaskBench, MuSiQue-Ans et WorkBench. La consommation augmente vers la droite et l’exactitude vers le haut. Les étiquettes donnent la latence p95 en secondes.</desc>',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/><g fill="{INK}" font-family="{FONT}">',
    ]
    for tick in range(y0, y1 + 1):
        out.append(f'<line x1="{left}" y1="{sy(tick):.2f}" x2="{right}" y2="{sy(tick):.2f}" stroke="{GRID}"/>')
        out.append(text(left - 11, sy(tick) + 5, f"{tick} %", 14, "end"))
    for tick in range(1, 5):
        out.append(f'<line x1="{sx(tick):.2f}" y1="{top}" x2="{sx(tick):.2f}" y2="{bottom}" stroke="{GRID}"/>')
        out.append(text(sx(tick), bottom + 24, f"{tick}×", 15, "middle"))
    out.append(text(22, (top + bottom) / 2, "Cas réussis", 16, "middle", extra=f' transform="rotate(-90 22 {(top + bottom) / 2})"'))
    out.append(text((left + right) / 2, height - 21, "Tokens par cas, multiple de Solo (moyenne des trois jeux)", 16, "middle"))
    for arch in ARCHS:
        v = s[arch]
        x, y = sx(v["cost"]), sy(v["accuracy"])
        dx, dy, anchor = GLOBAL_LABELS[arch]
        latency = f"p95 · {fr(v['p95_s'])} s" if v["p95_s"] is not None else "p95 non mesurée sur les jeux statiques"
        out.append(dot(x, y))
        out.append(text(x + dx, y + dy, LABEL[arch], 17, anchor, extra=f' style="{HALO}" font-weight="bold"'))
        out.append(text(x + dx, y + dy + 19, latency, 14, anchor, MUTED, f' style="{HALO}"'))
    out.append("</g></svg>")
    return "\n".join(out) + "\n"


def frontier_chart(per_dataset):
    width, height = 1200, 375
    pw, gap, left0, top, bottom = 318, 72, 78, 52, 253
    span = max(max(v["accuracy"] for v in s.values()) - min(v["accuracy"] for v in s.values()) for s in per_dataset.values())
    span = math.ceil(span / 2) * 2 + 2  # same vertical scale (points of accuracy per pixel) in every panel
    x0, x1 = 0.3, 4.75
    fronts = {}
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="title description">',
        '<title id="title">Compromis entre exactitude et consommation</title>',
        "",  # description, filled once the frontiers are known
        f'<rect width="{width}" height="{height}" rx="8" fill="#ffffff"/>',
        f'<g font-family="{FONT}" fill="{INK}">',
    ]
    for i, (key, name) in enumerate(DATASETS):
        s = per_dataset[key]
        left = left0 + i * (pw + gap)
        right = left + pw
        accs = [v["accuracy"] for v in s.values()]
        mid = (min(accs) + max(accs)) / 2
        y0 = math.floor((mid - span / 2) / 2) * 2
        if y0 + span < max(accs) + 0.6:
            y0 += 2
        sy = lambda a, y0=y0: bottom - (a - y0) / span * (bottom - top - 8)
        sx = lambda c, left=left: left + (c - x0) / (x1 - x0) * pw
        cases = s["solo"]["cases"]
        out.append(text(left, 31, name, 22, extra=' font-weight="bold"'))
        out.append(text(right, 31, f"{cases} cas", 14, "end", MUTED))
        for tick in range(y0, y0 + span + 1, 2):
            if sy(tick) < top - 10:
                continue
            out.append(f'<line x1="{left}" y1="{sy(tick):.2f}" x2="{right}" y2="{sy(tick):.2f}" stroke="{GRID}"/>')
            out.append(text(left - 10, sy(tick) + 5, f"{tick} %", 13, "end"))
        for tick in range(1, 5):
            out.append(f'<line x1="{sx(tick):.2f}" y1="{bottom}" x2="{sx(tick):.2f}" y2="{bottom + 5}" stroke="{AXIS}"/>')
            out.append(text(sx(tick), bottom + 24, f"{tick}×", 14, "middle"))
        out.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{AXIS}"/>')
        points = {a: (s[a]["cost"], s[a]["accuracy"]) for a in ARCHS}
        front = pareto(points)
        fronts[key] = front
        path = "L".join(f"{sx(points[a][0]):.3f},{sy(points[a][1]):.3f}" for a in front)
        out.append(f'<path d="M{path}" fill="none" stroke="{TEAL}" stroke-width="2.5"/>')
        for arch in ARCHS:
            x, y = sx(points[arch][0]), sy(points[arch][1])
            dx, dy, anchor = PANEL_LABELS[key][arch]
            color = TEAL if arch in front else GREY
            out.append(dot(x, y) if arch in front else diamond(x, y))
            out.append(text(x + dx, y + dy, LABEL[arch], 16, anchor, color, f' style="{HALO}"'))
    out.append(text(width / 2, 312, "Tokens par cas, multiple de Solo sur chaque jeu", 16, "middle"))
    out.append(text(16, (top + bottom) / 2, "Exactitude", 15, "middle", extra=f' transform="rotate(-90 16 {(top + bottom) / 2})"'))
    lx = width / 2 - 290
    out.append(f'<line x1="{lx}" y1="348" x2="{lx + 36}" y2="348" stroke="{TEAL}"/>')
    out.append(dot(lx + 18, 348))
    out.append(text(lx + 46, 353, "Frontière de Pareto observée", 16))
    out.append(diamond(lx + 348, 348))
    out.append(text(lx + 365, 353, "Architecture dominée", 16))
    out.append("</g></svg>")

    def names(arches):
        names = [LABEL[a] for a in arches]
        return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " et " + names[-1]

    parts = [f"{names(fronts[k])} sur {n}" for k, n in DATASETS]
    out[2] = (
        '<desc id="description">La frontière observée comprend '
        + ", ".join(parts[:-1]) + " et " + parts[-1]
        + ". Chaque point représente une architecture sur les cas communs du jeu.</desc>"
    )
    return "\n".join(out) + "\n", fronts


def main():
    rows = load()
    keys = [k for k, _ in DATASETS]
    overall = stats(rows, keys)
    cases = overall["solo"]["cases"]
    per_dataset = {k: stats(rows, [k]) for k in keys}
    (OUT / "performance-cout-latence.svg").write_text(global_chart(overall, cases), encoding="utf-8")
    svg, fronts = frontier_chart(per_dataset)
    (OUT / "exactitude-consommation.svg").write_text(svg, encoding="utf-8")
    print(f"{cases} cas communs")
    for arch in ARCHS:
        v = overall[arch]
        p = "—" if v["p95_s"] is None else f"{v['p95_s']:.1f} s"
        print(f"  {LABEL[arch]:9} {v['exact']}/{v['cases']} ({v['accuracy']:.1f} %)  {v['cost']:.2f}× Solo  p95 {p}")
    for key, name in DATASETS:
        print(f"  frontière {name}: {', '.join(LABEL[a] for a in fronts[key])}")


if __name__ == "__main__":
    main()
