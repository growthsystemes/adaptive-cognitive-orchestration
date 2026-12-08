"""Evaluate static routing policies on paired, complete structural-study traces."""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
from statistics import mean

import benchmark
from campaign import read_jsonl
from structural import FAMILIES


def load(path, split, require_solo=True):
    header, *rows = read_jsonl(path)
    if header.get("experiment") != "structural-v2" or header["split"] != split:
        raise ValueError(f"Expected a V2 {split} trace")
    arms = set(header["conditions"])
    groups = defaultdict(dict)
    for row in rows:
        key = (row["case"], row["seed"])
        arm = row["condition"]
        if row["error"] or arm in groups[key] or arm not in arms or row["seed"] not in header["seeds"]:
            raise ValueError("Duplicate, unexpected or technically failed observation")
        groups[key][arm] = row
    if ((require_solo and "solo" not in arms) or len(groups) != header["cases"] * len(header["seeds"])
            or any(set(g) != arms for g in groups.values())
            or len({case for case, _ in groups}) != header["cases"]):
        raise ValueError("Incomplete paired comparison")
    return header, groups


def features(row):
    f = row["features"]
    # The ontology record graph is hidden until read. Target count is public.
    hidden = row["family"] == "ontology"
    return [1, *[int(row["family"] == family) for family in FAMILIES],
            math.log2(f["parallel_width"])/5,
            0 if hidden else math.log2(f["dependency_depth"])/5,
            0 if hidden else f["coupling"],
            0 if hidden else math.log2(max(1, f["context_bytes"]))/15]


def heuristic(row, arms):
    f = row["features"]
    if row["family"] == "ontology":
        preferred = "mapreduce" if f["parallel_width"] > 1 else "solo"
    elif f["coupling"] > 0.1:
        preferred = "dag"
    elif f["parallel_width"] > 1:
        preferred = "mapreduce"
    elif row["family"] == "documents":
        preferred = "verifier"
    elif f["dependency_depth"] >= 8:
        preferred = "loop"
    else:
        preferred = "solo"
    return preferred if preferred in arms else "solo"


def cost(row):
    return row["input_tokens"] + row["output_tokens"]


def paired_cost(rows, solo):
    baseline = {(r["case"], r["seed"]): cost(r) for r in solo}
    strata = defaultdict(lambda: defaultdict(list))
    for r in rows:
        strata[r["family"]][r["case"]].append(cost(r) - baseline[r["case"], r["seed"]])
    by_family = [[mean(cases[k]) for k in sorted(cases)] for _, cases in sorted(strata.items())]
    n = sum(map(len, by_family))
    rng = random.Random(2047)
    samples = sorted(sum(sum(rng.choices(v, k=len(v))) for v in by_family)/n for _ in range(2000))
    return {"delta_tokens": sum(map(sum, by_family))/n, "bootstrap_95_tokens": [samples[49], samples[1949]]}


def fit(rows, scale, feature_vector=features):
    # Batch gradient descent for L2 logistic success and ridge token cost.
    data = [(feature_vector(r), int(r["correct"]), cost(r)/scale) for r in rows]
    n = len(data[0][0])
    def train(target, logistic):
        weights = [0.] * n
        for _ in range(150):
            gradient = [0.] * n
            for record in data:
                x = record[0]
                z = sum(w*v for w, v in zip(weights, x))
                prediction = sigmoid(z) if logistic else z
                residual = prediction - record[target]
                for i, v in enumerate(x):
                    gradient[i] += residual * v
            for i in range(n):
                weights[i] -= 0.2 * (gradient[i]/len(data) + (0.03 * weights[i] if i else 0))
        return weights
    return train(1, True), train(2, False)


def sigmoid(z):
    return 1/(1+math.exp(-max(-40, min(40, z))))


def predict(weights, x, scale):
    quality, tokens = (sum(w*v for w, v in zip(part, x)) for part in weights)
    return sigmoid(quality), scale * max(0., tokens)


def train_router(train, development, penalty):
    arms = [a for a in train["conditions"] if a != "adaptive"]
    if len(arms) < 2:
        raise ValueError("Router evaluation requires a solo and an alternative static arm")
    scale = mean(cost(g["solo"]) for g in development.values()) or 1
    def utility(r):
        return r["correct"] - penalty * cost(r) / scale
    swarms = [a for a in arms if a not in ("solo", "loop")]
    if not swarms:
        raise ValueError("Include at least one multi-agent arm for the fixed swarm comparison")
    fixed = max(swarms, key=lambda a: mean(utility(g[a]) for g in development.values()))
    models = {a: fit([g[a] for g in development.values()], scale) for a in arms}
    return scale, fixed, models


def choose(row, scale, models, penalty):
    x = features(row)
    estimates = {a: predict(model, x, scale) for a, model in models.items()}
    chosen = max(models, key=lambda a: estimates[a][0] - penalty * estimates[a][1]/scale)
    return chosen, {a: {"success_probability": p, "predicted_tokens": tokens}
                    for a, (p, tokens) in estimates.items()}


def evaluate(dev, test, penalty):
    train, development = load(dev, "dev")
    held, holdout = load(test, "holdout")
    for field in ("model", "temperature", "budget", "code", "seeds", "conditions", "family", "coupling", "sizes", "widths"):
        if train[field] != held[field]:
            raise ValueError(f"Development/holdout mismatch: {field}")
    if set(train["templates"]) & set(held["templates"]):
        raise ValueError("Overlapping templates")
    scale, fixed, models = train_router(train, development, penalty)
    arms = list(models)
    def utility(r):
        return r["correct"] - penalty * cost(r) / scale
    results = defaultdict(list)
    predictions = []
    for (case, seed), g in sorted(holdout.items()):
        ml, estimates = choose(g["solo"], scale, models, penalty)
        selections = {"always_solo": "solo", "always_swarm": fixed, "heuristic": heuristic(g["solo"], arms),
                      "learned": ml, "oracle_utility": max(arms, key=lambda a: utility(g[a])),
                      "oracle_accuracy": max(arms, key=lambda a: (g[a]["correct"], -cost(g[a])))}
        if "adaptive" in g:
            selections["adaptive_live"] = "adaptive"
        predictions.append(dict(case=case, seed=seed, chosen=ml, estimates=estimates))
        for name, a in selections.items():
            results[name].append(g[a])
    # Permute the learned choices across trials to match architecture frequencies.
    choices = [r["condition"] for r in results["learned"]]
    random.Random(7403).shuffle(choices)
    results["random_matched_mix"] = [holdout[k][a] for k, a in zip(sorted(holdout), choices)]
    summary = {k: {"correct": sum(r["correct"] for r in rs), "n": len(rs),
                   "mean_tokens": mean(map(cost, rs)), "mean_ms": mean(r["ms"] for r in rs),
                   "selected": dict(Counter(r["condition"] for r in rs)),
                   "paired_vs_solo": benchmark.paired_results(rs, results["always_solo"]),
                   "cost_vs_solo": paired_cost(rs, results["always_solo"])}
               for k, rs in results.items()}
    return dict(penalty=penalty, token_scale=scale, fixed_swarm=fixed, policies=summary, predictions=predictions)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dev", type=Path, required=True)
    target = p.add_mutually_exclusive_group(required=True)
    target.add_argument("--holdout", type=Path)
    target.add_argument("--task", type=Path, help="JSON with family and observable structural features")
    p.add_argument("--penalty", type=float, default=0.05)
    args = p.parse_args()
    if not math.isfinite(args.penalty) or args.penalty < 0:
        p.error("Penalty must be finite and nonnegative")
    if args.task:
        scale, _, models = train_router(*load(args.dev, "dev"), args.penalty)
        chosen, estimates = choose(json.loads(args.task.read_text(encoding="utf-8-sig")), scale, models, args.penalty)
        print(json.dumps(dict(chosen=chosen, estimates=estimates, penalty=args.penalty, token_scale=scale), indent=2))
    else:
        print(json.dumps(evaluate(args.dev, args.holdout, args.penalty), indent=2))
