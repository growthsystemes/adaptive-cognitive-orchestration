"""Recalcul des écarts appariés T1 à partir des CSV publiés."""
import csv
import itertools
import random
from pathlib import Path
from statistics import fmean, median

ROOT = Path(__file__).resolve().parent


def read(name):
    with (ROOT / name).open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def contrast(scores, first, second, rng):
    gaps = [scores[lake][first] - scores[lake][second] for lake in scores]
    n = len(gaps)
    delta = fmean(gaps)
    means = sorted(fmean(rng.choices(gaps, k=n)) for _ in range(10_000))
    extremes = sum(
        abs(fmean(s * g for s, g in zip(signs, gaps))) >= abs(delta) - 1e-12
        for signs in itertools.product((1, -1), repeat=n)
    )
    print(f"{first} − {second}  {delta:+.4f}  IC 95 % [{means[249]:+.4f}, "
          f"{means[9749]:+.4f}]  p = {extremes / 2**n:.4f}  "
          f"gains {sum(g > 0 for g in gaps)}/{n}")


def verify_traces(blocks, steps):
    traces = read("traces.csv")
    observations = read("observations.csv")

    def index(rows):
        return {(r["bloc"], r["lac"], r["mode"]): (r["appels"], r["secondes"]) for r in rows}

    if len(traces) != len(observations) or index(traces) != index(observations):
        raise ValueError("Activité incompatible avec observations.csv")
    runs = [r for r in traces if r["mode"] not in "AC"]
    totals = [sum(int(r[k]) for r in runs) for k in ("sessions", "appels", "outils", "tokens_generes")]
    if len(runs) != 105 or totals != [823, 23513, 28598, 20922685]:
        raise ValueError("Totaux des exécutions incohérents")
    print("Sessions, appels, outils, tokens générés", *totals)
    for mode in "ABCDEFGHI":
        rows = [r for r in traces if r["bloc"] == "1" and r["mode"] == mode]
        overlap = median(float(r["secondes_au_moins_deux"]) / float(r["secondes"]) for r in rows)
        print(mode, "chevauchement médian", f"{overlap:.1%}")
    team = [r for r in traces if r["mode"] == "D"]
    board_cost = sum(int(r["cout_tableau_seul"]) for r in team)
    cost = sum(int(r["depense"]) for r in observations if r["mode"] == "D")
    print("D, part des appels au tableau dans la dépense", f"{board_cost / cost:.1%}")

    def rank(r):
        return (int(r["format_valide"]), -int(r["contradictions"]), int(r["fichiers"]),
                int(r["expressions"]), -int(r["candidat"]))

    candidates = read("candidats.csv")
    if len(candidates) != 40:
        raise ValueError("Nombre de candidats inattendu")
    results = []
    for step in steps:
        group = [r for r in candidates if r["lac"] == step["lac"]]
        group.sort(key=lambda r: float(r["fin_s"]))
        if (sorted(r["candidat"] for r in group) != list("1234")
                or len({rank(r)[:3] for r in group}) != 1
                or any(float(r["T1"]) != float(step["essai" + r["candidat"]]) for r in group)
                or [r["candidat"] for r in group if r["retenu"] == "1"] != [step["choix"]]
                or max(group, key=rank)["candidat"] != step["choix"]):
            raise ValueError(f"Sélection incohérente sur {step['lac']}")
        results.append([float(max(group[:n], key=rank)["T1"]) for n in (1, 3, 4)])
    print("T1 après 1, 3 et 4 arrivées", *(f"{fmean(c):.4f}" for c in zip(*results)))

    reviews = read("relectures.csv")
    series = []
    for block, lake in [("1", k) for k in blocks["1"]] + [("2", "277309008")]:
        rows = [r for r in reviews if r["bloc"] == block and r["lac"] == lake]
        expected = [str(i) for i in range(len(rows) - 1)] + ["fin"]
        if ([r["etape"] for r in rows] != expected
                or float(rows[0]["T1"]) != blocks[block][lake]["A"]
                or float(rows[-1]["T1"]) != blocks[block][lake]["B"]):
            raise ValueError(f"Trajectoire incohérente sur {lake}")
        if block == "1":
            series.append(rows)
    for n in (0, 1, 2, 3, 4, 5, "stable", -1):
        chosen = [next(r for r in rows if r["modification"] == "0")
                  if n == "stable" else rows[n] for rows in series]
        print("Étape", n, "T1, secondes, unités",
              *(f"{fmean(float(r[k]) for r in chosen):.4f}" for k in ("T1", "secondes", "depense_approx")))
    # La ligne finale reprend B et peut inclure une dernière passe incomplète.
    changes = [float(b["T1"]) - float(a["T1"])
               for rows in series for a, b in itertools.pairwise(rows[:-1])]
    counts = (sum(x > 0 for x in changes), changes.count(0), sum(x < 0 for x in changes))
    if counts != (26, 92, 13):
        raise ValueError("Répartition des changements inattendue")
    print("Relectures en hausse, stables, en baisse", *counts)


def main():
    blocks = {"1": {}, "2": {}}
    for row in sorted(read("observations.csv"), key=lambda r: (r["jeu"], r["lac"])):
        lake = blocks[row["bloc"]].setdefault(row["lac"], {})
        score = float(row["T1"])
        if row["mode"] in lake or not 0 <= score <= 1:
            raise ValueError(f"Doublon ou note incorrecte pour {row['lac']}")
        lake[row["mode"]] = score

    for block, scores in blocks.items():
        required = set("ABCDEGHI" if block == "1" else "ABGHI")
        if len(scores) != 10 or any(set(s) - {"F"} != required for s in scores.values()):
            raise ValueError(f"Couverture incorrecte du bloc {block}")
        if sum("F" in s for s in scores.values()) != (5 if block == "1" else 0):
            raise ValueError("Nombre de paires incorrect")
        print(f"Bloc {block}")
        for mode in sorted(required):
            print(mode, f"{fmean(s[mode] for s in scores.values()):.4f}")
        # Conserver l’ordre du protocole pour reproduire le tirage des intervalles.
        rng = random.Random(1)
        for a, b in ("DB", "DC", "CB", "BA", "EC", "HA", "HI", "HG", "HB", "IA", "GA"):
            if {a, b} <= required:
                contrast(scores, a, b, rng)

    steps = read("etapes.csv")
    if len(steps) != 10 or {r["lac"] for r in steps} != set(blocks["1"]):
        raise ValueError("Lacs manquants ou dupliqués dans etapes.csv")
    for row in steps:
        scores = blocks["1"][row["lac"]]
        selected = float(row["essai" + row["choix"]])
        if (selected != scores["C"] or float(row["C"]) != selected
                or float(row["E"]) != scores["E"] or float(row["H_final"]) != scores["H"]):
            raise ValueError(f"Versions incohérentes pour {row['lac']}")
    verify_traces(blocks, steps)
    print("Brouillons et résultats finaux concordants.")


if __name__ == "__main__":
    main()
