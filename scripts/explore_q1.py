"""Exploratory analyses of the Q1 campaign, beyond the pre-registered plan (docs/ANALYSIS-PLAN-Q1.md).

    python3 scripts/explore_q1.py RUN_DIR --ensembles results/2026-12-08-workbench-ensembles/trials.jsonl \\
        --december results/2026-12-08/trials.jsonl [--out x.json]

Nothing here was planned before the results were read: every number is descriptive or exploratory.
"""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_q1 as q1  # noqa: E402


def ok(t):
    return bool(t["correct"]) and not t["error"]


def kind(t):
    return "write" if t["annotations"].get("reference_actions", 0) > 0 else "read_only"


def total_tokens(t):
    return sum((s.get("input_tokens") or 0) + (s.get("output_tokens") or 0) for s in t["steps"])


def truthy(value):
    return value is True or str(value) == "True"


# ---------- X1 · against the December ensembles, paired on the 317 shared tasks ----------

def x1_vs_ensembles(conditions, path):
    december = defaultdict(list)
    for row in map(json.loads, Path(path).read_text().splitlines()):
        december[row["condition"]].append(row)
    shared = {r["case"] for r in december["swarm"]}
    out = {"tasks": len(shared), "note": "December runs and Q1 ran on different days: independent draws, other server load"}
    rows = {}
    for name in ("C0", "C2", "C3", "C4"):
        trials = [t for t in conditions[name]["trials"] if t["seed"] == 42 and t["case"] in shared]
        rows[name] = q1.as_rows(trials)
        out[name] = {"success_pct": q1.rate(trials), "tokens_per_case": round(np.mean([total_tokens(t) for t in trials])),
                     "calls_per_case": round(float(np.mean([len(q1.calls(t)) for t in trials])), 2),
                     "p50_s": round(float(np.median([t["ms"] for t in trials])) / 1000, 1),
                     "p95_s": round(float(np.quantile([t["ms"] for t in trials], 0.95)) / 1000, 1)}
    for arm, trials in december.items():
        trials = [r for r in trials if r["case"] in shared]
        rows[arm] = [{"case": r["case"], "repetition": 42, "group": r["group"], "family": r["family"],
                      "correct": truthy(r["correct"]) and not truthy(r["error"])} for r in trials]
        ms = [float(r["duration_ms"]) for r in trials if r.get("duration_ms") not in (None, "", "None")]
        out[f"december_{arm}"] = {
            "success_pct": round(100 * float(np.mean([r["correct"] for r in rows[arm]])), 2),
            "tokens_per_case": round(float(np.mean([float(r["input_tokens"]) + float(r["output_tokens"]) for r in trials]))),
            "calls_per_case": round(float(np.mean([float(r["model_calls"]) for r in trials])), 2),
            "p50_s": round(float(np.median(ms)) / 1000, 1) if ms else None,
            "p95_s": round(float(np.quantile(ms, 0.95)) / 1000, 1) if ms else None}
    out["paired"] = {f"{a} - december_{b}": q1.paired(rows[a], rows[b])
                     for a in ("C2", "C3") for b in ("swarm", "vote", "solo") if b in rows}
    return out


# ---------- X2 · what C2 still gets wrong ----------

def x2_residual_failures(conditions):
    out = {}
    for name in ("C0", "C2", "C3"):
        by_case = defaultdict(list)
        for t in conditions[name]["trials"]:
            by_case[t["case"]].append(t)
        never = [c for c, ts in by_case.items() if not any(map(ok, ts))]
        failures = [t for t in conditions[name]["trials"] if not ok(t)]
        out[name] = {"failures": len(failures),
                     "failures_with_a_final_answer_pct": round(100 * sum(q1.failure_kind(t) != "no_final_answer"
                                                                         for t in failures) / max(1, len(failures)), 1),
                     "tasks_never_solved": len(never),
                     "never_solved_by_family": dict(Counter(by_case[c][0]["family"] for c in never)),
                     "never_solved_by_kind": dict(Counter(kind(by_case[c][0]) for c in never)),
                     "failures_by_family": dict(Counter(t["family"] for t in failures))}
    c2_never = {c for c in {t["case"] for t in conditions["C2"]["trials"]}
                if not any(ok(t) for t in conditions["C2"]["trials"] if t["case"] == c)}
    c3_never = {c for c in {t["case"] for t in conditions["C3"]["trials"]}
                if not any(ok(t) for t in conditions["C3"]["trials"] if t["case"] == c)}
    groups = Counter(t["group"] for t in conditions["C2"]["trials"] if t["case"] in c2_never and t["seed"] == 42)
    out["C2_and_C3_never_solved"] = len(c2_never & c3_never)
    out["C2_never_solved_templates"] = {"templates": len(groups), "largest_template_share": max(groups.values()) if groups else 0}
    return out


# ---------- X3 · noise between draws ----------

def x3_noise(conditions):
    out = {}
    for name, c in conditions.items():
        by_case = defaultdict(list)
        for t in c["trials"]:
            by_case[t["case"]].append(ok(t))
        mixed = sum(0 < sum(v) < len(v) for v in by_case.values())
        seeds = sorted({t["seed"] for t in c["trials"]})
        flips = []
        for a in range(len(seeds)):
            for b in range(a + 1, len(seeds)):
                x = {t["case"]: ok(t) for t in c["trials"] if t["seed"] == seeds[a]}
                y = {t["case"]: ok(t) for t in c["trials"] if t["seed"] == seeds[b]}
                flips.append(sum(x[k] != y[k] for k in x))
        out[name] = {"tasks_with_mixed_outcomes": mixed, "mixed_pct": round(100 * mixed / len(by_case), 1),
                     "mean_flips_between_two_seeds": round(float(np.mean(flips)), 1),
                     "success_pct_by_seed": {s: q1.rate([t for t in c["trials"] if t["seed"] == s]) for s in seeds}}
    return out


# ---------- X4 · cost and latency per trial ----------

def x4_cost(conditions):
    out = {}
    for name, c in conditions.items():
        trials = c["trials"]
        steps = [s for t in trials for s in q1.calls(t)]
        cached = sum(s.get("cached_input_tokens") or 0 for s in steps)
        prompt = sum(s.get("input_tokens") or 0 for s in steps)
        ms = [t["ms"] for t in trials]
        out[name] = {"generated_tokens_per_trial": round(np.mean([q1.generated(t) for t in trials])),
                     "input_tokens_per_trial": round(prompt / len(trials)),
                     "calls_per_trial": round(len(steps) / len(trials), 2),
                     "cached_input_share": round(cached / max(1, prompt), 3),
                     "p50_s": round(float(np.median(ms)) / 1000, 1), "p95_s": round(float(np.quantile(ms, 0.95)) / 1000, 1),
                     "truncated_call_pct": round(100 * sum(s.get("finish") == "length" for s in steps) / len(steps), 2),
                     "truncated_with_empty_answer_pct": round(100 * sum(s.get("finish") == "length" and not (s.get("text") or "").strip()
                                                                        for s in steps) / max(1, sum(s.get("finish") == "length" for s in steps)), 1)}
    return out


# ---------- X5 · reasoning length, turn rank and outcome ----------

def x5_reasoning(conditions):
    out = {}
    trials = conditions["C2"]["trials"] + conditions["C3"]["trials"]
    by_turn = defaultdict(list)
    for t in trials:
        for s in q1.calls(t):
            if s.get("attempt", 0) == 0 and s.get("reasoning_tokens") is not None:
                by_turn[min(s.get("workbench_turn") or 0, 6)].append(s["reasoning_tokens"])
    out["reasoning_tokens_by_turn_C2_C3"] = {("6+" if k == 6 else k): {"calls": len(v), "median": int(np.median(v)),
                                                                        "p90": int(np.quantile(v, 0.9))}
                                             for k, v in sorted(by_turn.items())}
    longest = [max((s.get("output_tokens") or 0) for s in q1.calls(t)) for t in trials]
    bins = ((0, 1024), (1025, 2048), (2049, 4096))
    out["success_by_longest_turn_C2_C3"] = {
        f"{lo}-{hi}": {"trials": sum(lo <= x <= hi for x in longest),
                       "success_pct": round(100 * float(np.mean([ok(t) for t, x in zip(trials, longest) if lo <= x <= hi])), 1)}
        for lo, hi in bins if any(lo <= x <= hi for x in longest)}
    family = defaultdict(list)
    for t in trials:
        family[t["family"]] += [(s.get("output_tokens") or 0) > 1024 for s in q1.calls(t) if s.get("attempt", 0) == 0]
    out["share_over_1024_by_family_C2_C3"] = {f: round(float(np.mean(v)), 3) for f, v in sorted(family.items())}
    turns = defaultdict(list)
    for t in trials:
        turns[ok(t)].append(len({s.get("workbench_turn") for s in q1.calls(t)}))
    out["agent_turns_median"] = {"success": float(np.median(turns[True])), "failure": float(np.median(turns[False]))}
    return out


# ---------- X6 · route by task kind ----------

def x6_routing(conditions):
    out = {"by_kind": {}}
    for name, c in conditions.items():
        out["by_kind"][name] = {k: q1.rate([t for t in c["trials"] if kind(t) == k]) for k in ("read_only", "write")}
    out["trials_by_kind"] = dict(Counter(kind(t) for t in conditions["C0"]["trials"]))
    route = []
    c2 = {(t["case"], t["seed"]): t for t in conditions["C2"]["trials"]}
    for t in conditions["C4"]["trials"]:
        route.append(t if kind(t) == "read_only" else c2[(t["case"], t["seed"])])
    out["oracle_kind_routing_C4_read_C2_write"] = {
        "success_pct": q1.rate(route), "generated_tokens_per_trial": round(np.mean([q1.generated(t) for t in route])),
        "note": "Uses the reference annotation, unknown at inference time: an upper bound for a router on task kind"}
    out["C2_alone"] = {"success_pct": q1.rate(conditions["C2"]["trials"]),
                       "generated_tokens_per_trial": round(np.mean([q1.generated(t) for t in conditions["C2"]["trials"]]))}
    return out


# ---------- X7 · what confidence can and cannot see ----------

def x7_silent_failures(conditions):
    out = {}
    for name in ("C0", "C2", "C4"):
        answered = [t for t in conditions[name]["trials"] if q1.failure_kind(t) != "no_final_answer"]
        prob, y = q1.out_of_fold(answered)
        out[name] = {"trials_with_final_answer": len(answered), "failures_among_them": int(np.sum(y == 0)),
                     "auroc_among_answered": round(q1.auroc(prob, y), 3)}
    return out


# ---------- X8 · what long reasoning is about ----------

# "evaluation" and "dataset" are left out: WorkBench calendars hold "performance evaluation" events.
PATTERNS = {"evaluator": r"\b(grader|graded|designer|benchmark|gold|expected answer|evaluator)\b",
            "ambiguity": r"\b(ambiguous|ambiguity|interpretation|interpret|unclear)\b",
            "hesitation": r"\b(wait|actually|hmm|let me reconsider|on second thought)\b"}


def x8_reasoning_content(conditions):
    import re
    calls_by_bin, hits = Counter(), defaultdict(Counter)
    duplicate = defaultdict(list)
    trials = []
    for name in ("C2", "C3"):
        for t in conditions[name]["trials"]:
            mentions = False
            for s in q1.calls(t):
                text, n = s.get("reasoning") or "", s.get("output_tokens") or 0
                b = ">2048" if n > 2048 else "1025-2048" if n > 1024 else "<=1024"
                calls_by_bin[b] += 1
                for key, pattern in PATTERNS.items():
                    hits[b][key] += bool(re.search(pattern, text, re.I))
                hits[b]["hesitation_words"] += len(re.findall(PATTERNS["hesitation"], text, re.I))
                sentences = [x.strip().lower() for x in re.split(r"(?<=[.!?\n])\s+", text) if len(x.strip()) > 20]
                if sentences:
                    duplicate[b].append(1 - len(set(sentences)) / len(sentences))
                mentions |= bool(re.search(PATTERNS["evaluator"], text, re.I))
            trials.append((mentions, ok(t)))
    out = {"calls_by_output_length_C2_C3": {}}
    for b in ("<=1024", "1025-2048", ">2048"):
        n = calls_by_bin[b]
        out["calls_by_output_length_C2_C3"][b] = {
            "calls": n, **{f"{k}_share": round(hits[b][k] / n, 3) for k in PATTERNS},
            "hesitation_words_per_call": round(hits[b]["hesitation_words"] / n, 1),
            "duplicate_sentence_share": round(float(np.mean(duplicate[b])), 4)}
    yes = [s for m, s in trials if m]
    no = [s for m, s in trials if not m]
    out["trials_mentioning_the_evaluator"] = {"trials": len(yes), "success_pct": round(100 * float(np.mean(yes)), 1),
                                              "other_trials": len(no), "other_success_pct": round(100 * float(np.mean(no)), 1)}
    truncated = [ok(t) for n in ("C2", "C3") for t in conditions[n]["trials"]
                 if any(s.get("finish") == "length" for s in q1.calls(t))]
    out["trials_with_a_turn_truncated_at_4096"] = {"trials": len(truncated),
                                                   "success_pct": round(100 * float(np.mean(truncated)), 1)}
    return out


# ---------- X9 · the December tasks no architecture solved ----------

def x9_december_hard_core(conditions, ensembles, december):
    rows = [json.loads(line) for line in Path(ensembles).read_text().splitlines()]
    shared = {r["case"] for r in rows}
    rows += [r for r in map(json.loads, Path(december).read_text().splitlines())
             if r.get("dataset") == "workbench" and r["case"] in shared]
    solved = defaultdict(bool)
    for r in rows:
        solved[r["case"]] |= truthy(r["correct"]) and not truthy(r["error"])
    hard = sorted(c for c in shared if not solved[c])
    out = {"tasks_failed_by_all_five_december_architectures": len(hard)}
    for name, c in conditions.items():
        wins = defaultdict(int)
        for t in c["trials"]:
            if t["case"] in hard:
                wins[t["case"]] += ok(t)
        out[name] = {"solved_at_least_once": sum(v > 0 for v in wins.values()),
                     "solved_three_times": sum(v == 3 for v in wins.values())}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--ensembles", required=True)
    parser.add_argument("--december", required=True, help="results/2026-12-08/trials.jsonl (Solo and Verifier)")
    parser.add_argument("--out")
    args = parser.parse_args()
    conditions = q1.load_run(args.run)
    report = {"X1_vs_december_ensembles": x1_vs_ensembles(conditions, args.ensembles),
              "X2_residual_failures": x2_residual_failures(conditions), "X3_noise": x3_noise(conditions),
              "X4_cost": x4_cost(conditions), "X5_reasoning": x5_reasoning(conditions),
              "X6_routing": x6_routing(conditions), "X7_silent_failures": x7_silent_failures(conditions),
              "X8_reasoning_content": x8_reasoning_content(conditions),
              "X9_december_hard_core": x9_december_hard_core(conditions, args.ensembles, args.december)}
    text = json.dumps(report, indent=1, ensure_ascii=False, default=str)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
