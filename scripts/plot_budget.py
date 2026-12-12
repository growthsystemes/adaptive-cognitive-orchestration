#!/usr/bin/env python3
"""Draw the WorkBench chart of the turn budget: Solo, Vote and Swarm at 1,024 and at 4,096 tokens per turn.

Standard library only. Keeps the 317 WorkBench tasks where the December evening run evaluated the ensembles, and reads:

- 1,024 tokens: Solo from results/2026-12-08/trials.jsonl, Vote and Swarm from
  results/2026-12-08-workbench-ensembles/trials.jsonl (December 8);
- 4,096 tokens: conditions R (Solo), V (Vote) and W (Swarm) from results/2026-12-11-q2a-workbench/trials.jsonl
  (December 11, seed 42).

Tokens (input + output) per case are a multiple of Solo at 1,024 tokens on the same tasks. The two campaigns ran on
different days on a shared server, so latency is not drawn. Writes results/2026-12-11-q2a-workbench/workbench-budget.svg.

Usage: python3 scripts/plot_budget.py
"""

import json
from pathlib import Path

from plot_results import AXIS, FONT, GREY, GRID, HALO, INK, MUTED, TEAL, diamond, dot, fr, pareto, text

ROOT = Path(__file__).resolve().parents[1]
DECEMBER = ROOT / "results" / "2026-12-08" / "trials.jsonl"
ENSEMBLES = ROOT / "results" / "2026-12-08-workbench-ensembles" / "trials.jsonl"
Q2A = ROOT / "results" / "2026-12-11-q2a-workbench" / "trials.jsonl"
OUT = ROOT / "results" / "2026-12-11-q2a-workbench" / "workbench-budget.svg"
ARCHS = [("solo", "Solo"), ("vote", "Vote"), ("swarm", "Swarm")]
Q2A_NAMES = {"R": "solo", "V": "vote", "W": "swarm"}


def read(path):
    with path.open() as handle:
        return [json.loads(line) for line in handle]


def load():
    december = [r for r in read(DECEMBER) + read(ENSEMBLES) if r["dataset"] == "workbench"]
    shared = {r["case"] for r in december if r["condition"] == "swarm"}
    groups = {}
    for r in december:
        if r["case"] in shared and r["condition"] in dict(ARCHS):
            groups.setdefault((r["condition"], 1024), []).append(r)
    for r in read(Q2A):
        if r["case"] in shared and r["condition"] in Q2A_NAMES and r["seed"] == 42:
            groups.setdefault((Q2A_NAMES[r["condition"]], 4096), []).append(r)
    return groups, len(shared)


def summarise(groups):
    out = {}
    for key, rows in groups.items():
        out[key] = {"cases": len(rows), "exact": sum(r["correct"] is True and not r["error"] for r in rows),
                    "tokens": sum(r["input_tokens"] + r["output_tokens"] for r in rows) / len(rows)}
    base = out[("solo", 1024)]["tokens"]
    for v in out.values():
        v["accuracy"] = 100 * v["exact"] / v["cases"]
        v["cost"] = v["tokens"] / base
    return out


# Label offsets (dx, dy, anchor) chosen so that labels never overlap a point or an arrow.
LABELS = {("solo", 1024): (10, 18, "start"), ("vote", 1024): (10, 18, "start"), ("swarm", 1024): (12, 6, "start"),
          ("solo", 4096): (12, -26, "start"), ("vote", 4096): (-12, -30, "end"), ("swarm", 4096): (-12, -30, "end")}


def chart(s, cases):
    width, height = 900, 375
    left, right, top, bottom = 85, 860, 30, 300
    y0, y1 = 80, 98
    x0, x1 = 0.6, 4.4
    sx = lambda c: left + (c - x0) / (x1 - x0) * (right - left)
    sy = lambda a: bottom - (a - y0) / (y1 - y0) * (bottom - top)
    points = {k: (v["cost"], v["accuracy"]) for k, v in s.items()}
    front = pareto(points)
    names = {k: f"{dict(ARCHS)[k[0]]} · {k[1]:,}".replace(",", " ") for k in s}
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" role="img" aria-labelledby="titre description">',
        f'<title id="titre">WorkBench : Solo, Vote et Swarm à 1 024 et à 4 096 tokens par tour, sur {cases} tâches</title>',
        '<desc id="description">Relever le plafond par tour déplace les trois architectures vers le haut à consommation presque constante. '
        f'La frontière observée comprend {", ".join(names[k] for k in front[:-1])} et {names[front[-1]]}.</desc>',
        f'<rect width="{width}" height="{height}" fill="#ffffff"/>',
        '<defs><marker id="fleche" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">'
        f'<path d="M 0 0 L 10 5 L 0 10 z" fill="{AXIS}"/></marker></defs>',
        f'<g fill="{INK}" font-family="{FONT}">',
    ]
    for tick in range(y0, y1 + 1, 2):
        out.append(f'<line x1="{left}" y1="{sy(tick):.2f}" x2="{right}" y2="{sy(tick):.2f}" stroke="{GRID}"/>')
        out.append(text(left - 11, sy(tick) + 5, f"{tick} %", 14, "end"))
    for tick in range(1, 5):
        out.append(f'<line x1="{sx(tick):.2f}" y1="{bottom}" x2="{sx(tick):.2f}" y2="{bottom + 5}" stroke="{AXIS}"/>')
        out.append(text(sx(tick), bottom + 24, f"{tick}×", 15, "middle"))
    out.append(f'<line x1="{left}" y1="{bottom}" x2="{right}" y2="{bottom}" stroke="{AXIS}"/>')
    out.append(text(22, (top + bottom) / 2, "Tâches réussies", 16, "middle", extra=f' transform="rotate(-90 22 {(top + bottom) / 2})"'))
    out.append(text((left + right) / 2, bottom + 52, "Tokens par tâche, multiple de Solo à 1 024 tokens par tour", 16, "middle"))
    for arch, _ in ARCHS:
        (xa, ya), (xb, yb) = points[(arch, 1024)], points[(arch, 4096)]
        ax, ay, bx, by = sx(xa), sy(ya), sx(xb), sy(yb)
        length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        ux, uy = (bx - ax) / length, (by - ay) / length
        out.append(f'<line x1="{ax + 9 * ux:.2f}" y1="{ay + 9 * uy:.2f}" x2="{bx - 10 * ux:.2f}" y2="{by - 10 * uy:.2f}" '
                   f'stroke="{AXIS}" stroke-width="1.5" stroke-dasharray="4 3" marker-end="url(#fleche)"/>')
    path = "L".join(f"{sx(points[k][0]):.3f},{sy(points[k][1]):.3f}" for k in front)
    out.append(f'<path d="M{path}" fill="none" stroke="{TEAL}" stroke-width="2.5"/>')
    for key in s:
        x, y = sx(points[key][0]), sy(points[key][1])
        dx, dy, anchor = LABELS[key]
        on_front = key in front
        out.append(dot(x, y) if on_front else diamond(x, y))
        out.append(text(x + dx, y + dy, names[key], 16, anchor, TEAL if on_front else GREY,
                        f' style="{HALO}"' + (' font-weight="bold"' if key[1] == 4096 else "")))
        out.append(text(x + dx, y + dy + 18, f"{fr(s[key]['accuracy'])} % · {fr(s[key]['cost'], 2)}×", 13, anchor, MUTED,
                        f' style="{HALO}"'))
    out.append("</g></svg>")
    return "\n".join(out) + "\n", front, names


def main():
    groups, cases = load()
    s = summarise(groups)
    svg, front, names = chart(s, cases)
    OUT.write_text(svg, encoding="utf-8")
    print(f"{cases} tâches communes")
    for key, v in sorted(s.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        print(f"  {names[key]:14} {v['exact']}/{v['cases']} ({v['accuracy']:.1f} %)  {v['cost']:.2f}× Solo 1 024")
    print("  frontière:", ", ".join(names[k] for k in front))


if __name__ == "__main__":
    main()
