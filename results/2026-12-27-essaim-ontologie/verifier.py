"""Recalcul des écarts appariés T1 à partir des deux CSV publiés."""
import csv
import itertools
import random
from pathlib import Path
from statistics import fmean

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
    print("Brouillons et résultats finaux concordants.")


if __name__ == "__main__":
    main()
