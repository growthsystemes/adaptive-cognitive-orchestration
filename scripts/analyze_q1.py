"""Run the pre-registered Q1 analysis (docs/ANALYSIS-PLAN-Q1.md) on a finished campaign.

    python3 scripts/analyze_q1.py RUN_DIR [--december results/2026-12-08/trials.jsonl] [--out report.json]

RUN_DIR holds one merged trace per condition, named C0-*.jsonl ... C4-*.jsonl.
Prints a readable summary; --out also writes every number as JSON.
"""
import argparse
from collections import Counter, defaultdict
import glob
import json
import math
from pathlib import Path
import random
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks" / "qwen_swarm"))
import benchmark as bench  # noqa: E402

REQUIRED = ("reasoning_tokens", "started_at", "prompt_sha256", "request_seed", "response_id",
            "system_fingerprint", "workbench_turn", "attempt", "finish", "input_tokens", "output_tokens",
            "cached_input_tokens")
CONTRASTS = (("H1", "C2", "C0"), ("H2", "C3", "C2"), ("H3", "C1", "C0"), ("H4", "C4", "C0"))
FLIPS = 20_000


# ---------- loading and gates ----------

def load_run(run):
    conditions = {}
    for path in sorted(glob.glob(str(Path(run) / "C[0-9]*.jsonl"))):
        rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
        name = Path(path).stem.split("-")[0]
        conditions[name] = {"header": rows[0], "trials": [r for r in rows if r.get("type") == "trial"]}
    return conditions


def calls(trial):
    return [s for s in trial["steps"] if "error" not in s]


def gates(conditions):
    out = {}
    fingerprints = Counter()
    for name, c in conditions.items():
        trials, header = c["trials"], c["header"]
        keys = [(t["case"], t["seed"]) for t in trials]
        steps = [s for t in trials for s in calls(t)]
        fingerprints.update(s.get("system_fingerprint") for s in steps)
        missing = {f: sum(s.get(f) is None for s in steps) for f in REQUIRED}
        if header.get("thinking"):
            missing["reasoning"] = sum(not s.get("reasoning") for s in steps if s.get("finish") == "stop")
        out[name] = {"trials": len(trials), "planned": header.get("trials"), "duplicates": len(keys) - len(set(keys)),
                     "transport_errors": sum(bool(t["error"]) for t in trials),
                     "missing_fields": {k: v for k, v in missing.items() if v}}
    errors = {n: g["transport_errors"] for n, g in out.items()}
    total = sum(g["trials"] for g in out.values())
    ok = (all(g["trials"] == g["planned"] and not g["duplicates"] and not g["missing_fields"] for g in out.values())
          and sum(errors.values()) < 0.01 * total
          and (not sum(errors.values()) or max(errors.values()) <= 0.5 * sum(errors.values()))
          and len(fingerprints) == 1)
    return {"ok": ok, "conditions": out, "fingerprints": dict(fingerprints)}


# ---------- statistics ----------

def as_rows(trials, drop_errors=False):
    return [{"case": t["case"], "repetition": t["seed"], "group": t["group"], "family": t["family"],
             "correct": bool(t["correct"]) and not t["error"]} for t in trials if not (drop_errors and t["error"])]


def sign_flip_p(rows, baseline, seed=2047):
    truth = {(r["case"], r["repetition"]): r["correct"] for r in baseline}
    by_group = defaultdict(int)
    for r in rows:
        key = (r["case"], r["repetition"])
        if key in truth:
            by_group[r["group"]] += int(r["correct"]) - int(truth[key])
    sums = np.array(list(by_group.values()), dtype=float)
    observed = abs(sums.sum())
    if not observed:
        return 1.0
    rng = np.random.default_rng(seed)
    flips = rng.choice((-1.0, 1.0), size=(FLIPS, len(sums)))
    return float((np.sum(np.abs(flips @ sums) >= observed - 1e-9) + 1) / (FLIPS + 1))


def paired(rows, baseline):
    keys = {(r["case"], r["repetition"]) for r in baseline}
    rows = [r for r in rows if (r["case"], r["repetition"]) in keys]
    if not rows:
        return None
    result = bench.paired_results(rows, baseline, cluster="group")
    result["p_sign_flip"] = sign_flip_p(rows, baseline)
    return result


def holm(pvalues):
    order = sorted(pvalues, key=pvalues.get)
    adjusted, running = {}, 0.0
    for rank, name in enumerate(order):
        running = max(running, min(1.0, (len(order) - rank) * pvalues[name]))
        adjusted[name] = running
    return adjusted


def rate(trials):
    return round(100 * sum(bool(t["correct"]) and not t["error"] for t in trials) / max(1, len(trials)), 2)


# ---------- confirmatory ----------

def confirmatory(conditions, december, pilot_cases=frozenset()):
    out = {"success_pct": {n: rate(c["trials"]) for n, c in conditions.items()}, "contrasts": {}}
    pvalues = {}
    for label, treated, control in CONTRASTS:
        if treated in conditions and control in conditions:
            main = paired(as_rows(conditions[treated]["trials"]), as_rows(conditions[control]["trials"]))
            sens = paired(as_rows(conditions[treated]["trials"], True), as_rows(conditions[control]["trials"], True))
            fresh = paired([r for r in as_rows(conditions[treated]["trials"]) if r["case"] not in pilot_cases],
                           [r for r in as_rows(conditions[control]["trials"]) if r["case"] not in pilot_cases])
            out["contrasts"][label] = {"contrast": f"{treated} - {control}", **main,
                                       "without_transport_errors": {k: sens[k] for k in ("delta_pp", "bootstrap_95_pp")},
                                       "without_pilot_tasks": fresh}
            pvalues[label] = main["p_sign_flip"]
    for label, p in holm(pvalues).items():
        out["contrasts"][label]["p_holm"] = round(p, 4)
    if december and "C0" in conditions:
        c0 = [r for r in as_rows(conditions["C0"]["trials"]) if r["repetition"] == 42]
        out["december_replication"] = paired(c0, december)
    return out


# ---------- mechanisms ----------

def per_task_long_share(trials, threshold=1024):
    share = defaultdict(list)
    for t in trials:
        share[t["case"]] += [s["output_tokens"] > threshold for s in calls(t)]
    return {case: sum(v) / len(v) for case, v in share.items() if v}


def m1_truncation_mediation(conditions):
    if not all(n in conditions for n in ("C0", "C2", "C3")):
        return None
    long_share = per_task_long_share(conditions["C3"]["trials"])
    out = {}
    for stratum, keep in (("no_turn_over_1024_in_C3", lambda s: s == 0), ("some_turn_over_1024_in_C3", lambda s: s > 0)):
        cases = {c for c, s in long_share.items() if keep(s)}
        c2 = [r for r in as_rows(conditions["C2"]["trials"]) if r["case"] in cases]
        c0 = [r for r in as_rows(conditions["C0"]["trials"]) if r["case"] in cases]
        out[stratum] = {"tasks": len(cases), "C0_pct": rate([t for t in conditions["C0"]["trials"] if t["case"] in cases]),
                        "C2_pct": rate([t for t in conditions["C2"]["trials"] if t["case"] in cases]),
                        "C2_minus_C0": paired(c2, c0)}
    return out


def m2_natural_length(conditions):
    out = {}
    first = [s for n in ("C2", "C3") if n in conditions for t in conditions[n]["trials"] for s in calls(t)
             if s.get("attempt", 0) == 0]
    if not first:
        return None
    tokens = np.array([s["output_tokens"] for s in first])
    out["first_draw_calls"] = len(tokens)
    out["quantiles"] = {q: int(np.quantile(tokens, q / 100)) for q in (50, 75, 90, 95, 99)}
    out["share_over_1024"] = round(float(np.mean(tokens > 1024)), 4)
    by_turn = defaultdict(list)
    for s in first:
        by_turn[min(s.get("workbench_turn") or 0, 6)].append(s["output_tokens"] > 1024)
    out["share_over_1024_by_turn"] = {("6+" if k == 6 else k): round(sum(v) / len(v), 4) for k, v in sorted(by_turn.items())}
    if "C0" in conditions:
        c0 = [s for t in conditions["C0"]["trials"] for s in calls(t)]
        out["C0_truncation_rate"] = round(sum(s.get("finish") == "length" for s in c0) / max(1, len(c0)), 4)
    return out


def m3_resample_correlation(conditions):
    out = {}
    for name in ("C1", "C3"):
        if name not in conditions:
            continue
        first, after = [], []
        for t in conditions[name]["trials"]:
            steps = calls(t)
            first += [s.get("finish") == "length" for s in steps if s.get("attempt", 0) == 0]
            for i, s in enumerate(steps):
                if s.get("discarded_truncation") and i + 1 < len(steps):
                    nxt = steps[i + 1]
                    if nxt.get("workbench_turn") == s.get("workbench_turn") and nxt.get("attempt") == s.get("attempt", 0) + 1:
                        after.append(nxt.get("finish") == "length")
        out[name] = {"first_draw_truncation_rate": round(sum(first) / max(1, len(first)), 4),
                     "resamples": len(after),
                     "truncation_rate_after_truncation": round(sum(after) / len(after), 4) if after else None}
    return out


def failure_kind(t):
    answer = t.get("answer")
    final = answer.get("final") if isinstance(answer, dict) else None
    if t["error"]:
        return "transport_error"
    if t["correct"]:
        return "success"
    if final is None:
        return "no_final_answer"
    if (t.get("metrics") or {}).get("side_effects", 0) > 0:
        return "wrong_side_effects"
    return "closed_with_wrong_state"


def m4_failures(conditions):
    return {n: dict(Counter(failure_kind(t) for t in c["trials"])) for n, c in conditions.items()}


def m5_reliability(conditions):
    out = {}
    for name, c in conditions.items():
        by_case = defaultdict(list)
        for t in c["trials"]:
            by_case[t["case"]].append(bool(t["correct"]) and not t["error"])
        n = min(len(v) for v in by_case.values())
        if n < 2:
            out[name] = {"seeds": n}
            continue
        k = np.array([sum(v[:n]) for v in by_case.values()], dtype=float)
        p = k / n
        msb = n * np.var(p, ddof=1)
        msw = np.sum(k * (1 - p)) / (len(k) * (n - 1))
        out[name] = {"seeds": n, "successes_out_of_n": {int(i): int(np.sum(k == i)) for i in range(n + 1)},
                     "pass_at_n_pct": round(100 * float(np.mean(k > 0)), 2),
                     "pass_all_n_pct": round(100 * float(np.mean(k == n)), 2),
                     "task_variance_share": round(float((msb - msw) / (msb + (n - 1) * msw)), 3) if msb + msw else None}
    return out


def m6_thinking(conditions):
    if "C0" not in conditions or "C4" not in conditions:
        return None
    out = {}
    slices = {"family": lambda t: t["family"],
              "kind": lambda t: "write" if t["annotations"].get("reference_actions", 0) > 0 else "read_only"}
    for dimension, key in slices.items():
        values = sorted({key(t) for t in conditions["C0"]["trials"]})
        out[dimension] = {}
        for value in values:
            c4 = [t for t in conditions["C4"]["trials"] if key(t) == value]
            c0 = [t for t in conditions["C0"]["trials"] if key(t) == value]
            out[dimension][value] = {"C0_pct": rate(c0), "C4_pct": rate(c4), "C4_minus_C0": paired(as_rows(c4), as_rows(c0))}
    return out


# ---------- exploratory ----------

def features(t):
    steps = calls(t)
    last = next((s for s in reversed(steps) if s.get("logprobs") and s["logprobs"].get("answer")), None)
    answer = last["logprobs"]["answer"] if last else {}
    return [answer.get("mean") or 0.0, answer.get("min") or 0.0, answer.get("mean_top2_margin") or 0.0,
            math.log1p(sum(s.get("reasoning_tokens") or 0 for s in steps)), len(steps),
            sum(bool(s.get("format_error")) for s in steps), sum(s.get("finish") == "length" for s in steps),
            float(isinstance(t.get("answer"), dict) and t["answer"].get("final") is not None)]


FEATURE_NAMES = ("answer_logprob_mean", "answer_logprob_min", "answer_top2_margin", "log_reasoning_tokens",
                 "calls", "format_repairs", "truncations", "has_final_answer")


def logistic(x, y, l2=1.0, iterations=50):
    w = np.zeros(x.shape[1])
    for _ in range(iterations):
        p = 1 / (1 + np.exp(-x @ w))
        gradient = x.T @ (p - y) + l2 * np.r_[0, w[1:]]
        hessian = x.T @ (x * (p * (1 - p))[:, None]) + l2 * np.diag(np.r_[0, np.ones(len(w) - 1)])
        w -= np.linalg.solve(hessian, gradient)
    return w


def out_of_fold(trials):
    """Leave-one-template-out probabilities of success."""
    x = np.array([features(t) for t in trials])
    y = np.array([float(bool(t["correct"]) and not t["error"]) for t in trials])
    groups = np.array([t["group"] for t in trials])
    prob = np.zeros(len(y))
    for g in np.unique(groups):
        train, test = groups != g, groups == g
        mu, sd = x[train].mean(0), x[train].std(0) + 1e-9
        design = lambda m: np.c_[np.ones(len(m)), (m - mu) / sd]  # noqa: E731
        prob[test] = 1 / (1 + np.exp(-design(x[test]) @ logistic(design(x[train]), y[train])))
    return prob, y


def auroc(score, y):
    pos, neg = score[y == 1], score[y == 0]
    if not len(pos) or not len(neg):
        return None
    ranks = np.argsort(np.argsort(np.r_[pos, neg])) + 1.0
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def e1_confidence(conditions):
    out = {}
    for name, c in conditions.items():
        prob, y = out_of_fold(c["trials"])
        order = np.argsort(-prob)
        coverage = {}
        for keep in (1.0, 0.9, 0.8, 0.7, 0.5):
            kept = order[:max(1, int(round(keep * len(order))))]
            coverage[f"{int(keep * 100)}%"] = round(100 * float(y[kept].mean()), 2)
        score = auroc(prob, y)
        # Fewer than 30 failures: the out-of-fold model has too little to learn from; read the AUROC as noise.
        out[name] = {"auroc": round(score, 3) if score is not None else None, "failures": int(np.sum(y == 0)),
                     "reliable": bool(np.sum(y == 0) >= 30),
                     "success_pct_when_answering_most_confident": coverage}
    return out


def generated(t):
    return sum(s.get("output_tokens") or 0 for s in t["steps"])


def e2_cascade(conditions):
    if "C4" not in conditions or "C2" not in conditions:
        return None
    first = conditions["C4"]["trials"]
    second = {(t["case"], t["seed"]): t for t in conditions["C2"]["trials"]}
    first = [t for t in first if (t["case"], t["seed"]) in second]
    prob, y = out_of_fold(first)
    order = np.argsort(prob)  # least confident first
    curve = []
    for share in (0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.8, 1.0):
        escalate = set(order[:int(round(share * len(order)))].tolist())
        correct = tokens = 0
        for i, t in enumerate(first):
            other = second[(t["case"], t["seed"])]
            tokens += generated(t) + (generated(other) if i in escalate else 0)
            correct += (bool(other["correct"]) and not other["error"]) if i in escalate else y[i]
        curve.append({"escalated_pct": int(share * 100), "success_pct": round(100 * correct / len(first), 2),
                      "generated_tokens_per_trial": round(tokens / len(first))})
    alone = conditions["C2"]["trials"]
    return {"curve": curve, "C2_alone": {"success_pct": rate(alone),
                                         "generated_tokens_per_trial": round(sum(map(generated, alone)) / len(alone))}}


def e3_cost(conditions):
    out = {}
    for name, c in conditions.items():
        trials = c["trials"]
        wins = max(1, sum(bool(t["correct"]) and not t["error"] for t in trials))
        steps = [s for t in trials for s in calls(t)]
        uncached = sum((s.get("input_tokens") or 0) - (s.get("cached_input_tokens") or 0) for s in steps)
        out[name] = {"generated_tokens_per_success": round(sum(map(generated, trials)) / wins),
                     "uncached_input_tokens_per_success": round(uncached / wins),
                     "seconds_per_success": round(sum(t["ms"] for t in trials) / 1000 / wins, 1)}
    return out


# ---------- report ----------

def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--december")
    parser.add_argument("--out")
    parser.add_argument("--pilot", help="A pilot trace whose tasks are also reported apart")
    parser.add_argument("--skip-gates", action="store_true", help="Analyse a partial or pilot run")
    args = parser.parse_args()
    random.seed(2047)
    conditions = load_run(args.run)
    report = {"gates": gates(conditions)}
    if not report["gates"]["ok"] and not args.skip_gates:
        print(json.dumps(report, indent=1))
        print("Gates failed: analysis not run (use --skip-gates for a pilot).", file=sys.stderr)
        return 1
    december = None
    if args.december:
        december = [{"case": r["case"], "repetition": 42, "group": r["group"], "family": r["family"],
                     "correct": bool(r["correct"])}
                    for r in map(json.loads, Path(args.december).read_text().splitlines())
                    if r.get("dataset") == "workbench" and r.get("condition") == "solo"]
    pilot_cases = frozenset()
    if args.pilot:
        rows = (json.loads(line) for line in Path(args.pilot).read_text().splitlines() if line.strip())
        pilot_cases = frozenset(row["case"] for row in rows if row.get("type") == "trial")
    report["confirmatory"] = confirmatory(conditions, december, pilot_cases)
    report["mechanisms"] = {"M1_truncation_mediation": m1_truncation_mediation(conditions),
                            "M2_natural_length": m2_natural_length(conditions),
                            "M3_resample_correlation": m3_resample_correlation(conditions),
                            "M4_failures": m4_failures(conditions), "M5_reliability": m5_reliability(conditions),
                            "M6_thinking": m6_thinking(conditions)}
    report["exploratory"] = {"E1_confidence": e1_confidence(conditions), "E2_cascade": e2_cascade(conditions),
                             "E3_cost": e3_cost(conditions), "features": FEATURE_NAMES}
    text = json.dumps(report, indent=1, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
