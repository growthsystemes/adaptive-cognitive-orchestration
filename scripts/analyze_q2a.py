"""Run the pre-registered Q2a analysis (docs/ANALYSIS-PLAN-Q2A.md) on a finished campaign.

    python3 scripts/analyze_q2a.py RUN_DIR --q1 Q1_RUN_DIR [--ensembles results/2026-12-08-workbench-ensembles/trials.jsonl]
                                   [--out report.json] [--skip-gates]

RUN_DIR holds one merged trace per condition, named R-*.jsonl, S-*.jsonl, V-*.jsonl and W-*.jsonl.
Q1_RUN_DIR holds the raw Q1 traces; C2-*.jsonl is the control of A1, A2 and the drift check.
"""
import argparse
from collections import Counter, defaultdict
import glob
import json
from pathlib import Path
import re
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_q1 as q1  # noqa: E402
from research_output import tool_output  # noqa: E402  (benchmarks/qwen_swarm, on the path via analyze_q1)

PLANNED = {"R": 530, "S": 1590, "V": 530, "W": 530}
ENSEMBLES = ("V", "W")
TURN_CAP = 4096
# Fixed by the plan, from the exploratory analysis of Q1 (scripts/explore_q1.py, X5).
EVALUATOR = re.compile(r"\b(grader|graded|designer|benchmark|gold|expected answer|evaluator)\b", re.I)
AMBIGUITY = re.compile(r"\b(ambiguous|ambiguity|interpretation|interpret|unclear)\b", re.I)
HESITATION = re.compile(r"\b(wait|actually|hmm|let me reconsider|on second thought)\b", re.I)
# Tasks where C4 (no thinking) beat C2 and C3 in Q1 (exploration.json, X6).
THINKING_HURTS = ("calendar/101", "email/22", "multi_domain/173", "analytics/74", "multi_domain/24", "calendar/25",
                  "customer_relationship_manager/25", "project_management/77")


def load(run, pattern):
    out = {}
    for path in sorted(glob.glob(str(Path(run) / pattern))):
        rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
        out[Path(path).stem.split("-")[0]] = {"header": rows[0], "trials": [r for r in rows if r.get("type") == "trial"]}
    return out


def ok(t):
    return bool(t["correct"]) and not t["error"]


def mentions_evaluator(t):
    return any(EVALUATOR.search(s.get("reasoning") or "") for s in q1.calls(t))


def seed(trials, value=42):
    return [t for t in trials if t["seed"] == value]


def indicator_rows(trials, predicate):
    return [{"case": t["case"], "repetition": t["seed"], "group": t["group"], "family": t["family"],
             "correct": bool(predicate(t))} for t in trials]


# ---------- gates ----------

def gates(conditions, c2):
    out, fingerprints = {}, Counter()
    for name, c in conditions.items():
        trials = c["trials"]
        steps = [s for t in trials for s in q1.calls(t)]
        fingerprints.update(s.get("system_fingerprint") for s in steps)
        required = [f for f in q1.REQUIRED if not (name in ENSEMBLES and f == "attempt")]
        missing = {f: sum(s.get(f) is None for s in steps) for f in required}
        missing["reasoning"] = sum(not s.get("reasoning") for s in steps
                                   if s.get("finish") == "stop" and (s.get("reasoning_tokens") or 0) > 0)
        keys = [(t["case"], t["seed"]) for t in trials]
        out[name] = {"trials": len(trials), "planned": PLANNED.get(name), "duplicates": len(keys) - len(set(keys)),
                     "transport_errors": sum(bool(t["error"]) for t in trials),
                     "missing_fields": {k: v for k, v in missing.items() if v}}
        if name in ENSEMBLES:
            out[name]["calls_below_turn_cap_pct"] = round(100 * sum((s.get("cap") or TURN_CAP) < TURN_CAP for s in steps)
                                                          / max(1, len(steps)), 2)
    errors = {n: g["transport_errors"] for n, g in out.items()}
    total = sum(g["trials"] for g in out.values())
    c2_prints = Counter(s.get("system_fingerprint") for t in c2["trials"] for s in q1.calls(t))
    drift = q1.paired(q1.as_rows(seed(conditions["R"]["trials"])), q1.as_rows(seed(c2["trials"])))
    same_server = len(fingerprints) == 1 and set(fingerprints) == set(c2_prints)
    no_drift = drift is not None and drift["bootstrap_95_pp"][0] <= 0 <= drift["bootstrap_95_pp"][1]
    complete = all(g["trials"] == g["planned"] and not g["duplicates"] and not g["missing_fields"] for g in out.values())
    transport = sum(errors.values()) < 0.01 * total and (not sum(errors.values())
                                                         or max(errors.values()) <= 0.5 * sum(errors.values()))
    budget = all(out[n]["calls_below_turn_cap_pct"] < 2 for n in ENSEMBLES if n in out)
    return {"ok": complete and transport and len(fingerprints) == 1, "complete": complete, "transport": transport,
            "single_fingerprint": len(fingerprints) == 1, "same_server_as_q1": same_server,
            "R_minus_C2_seed42": drift, "no_drift": no_drift, "ensemble_budget_ok": budget,
            "cross_campaign_contrasts_confirmatory": same_server and no_drift,
            "conditions": out, "fingerprints": dict(fingerprints), "q1_fingerprints": dict(c2_prints)}


# ---------- confirmatory ----------

def confirmatory(conditions, c2, cross_campaign):
    s_trials = conditions["S"]["trials"]
    control = c2["trials"] if cross_campaign else seed(conditions["R"]["trials"])
    treated = s_trials if cross_campaign else seed(s_trials)
    label = "S - C2 (Q1)" if cross_campaign else "S - R (seed 42, fallback: drift or server change)"
    contrasts = {
        "A1": {"contrast": label, "measure": "success",
               **q1.paired(q1.as_rows(treated), q1.as_rows(control))},
        "A2": {"contrast": label, "measure": "share of trials whose reasoning mentions the evaluator",
               "treated_pct": round(100 * float(np.mean([mentions_evaluator(t) for t in treated])), 2),
               "control_pct": round(100 * float(np.mean([mentions_evaluator(t) for t in control])), 2),
               **q1.paired(indicator_rows(treated, mentions_evaluator), indicator_rows(control, mentions_evaluator))},
        "B1": {"contrast": "W - R (seed 42)", "measure": "success",
               **q1.paired(q1.as_rows(conditions["W"]["trials"]), q1.as_rows(seed(conditions["R"]["trials"])))},
        "B2": {"contrast": "V - R (seed 42)", "measure": "success",
               **q1.paired(q1.as_rows(conditions["V"]["trials"]), q1.as_rows(seed(conditions["R"]["trials"])))},
    }
    for name, p in q1.holm({k: v["p_sign_flip"] for k, v in contrasts.items()}).items():
        contrasts[name]["p_holm"] = round(p, 4)
    for name in ("B1", "B2"):
        low, high = contrasts[name]["bootstrap_95_pp"]
        contrasts[name]["reading"] = ("decision gain" if low > 0 else "any gain below 3 points" if high < 3
                                      else "loss" if high < 0 else "inconclusive")
    contrasts["A1"]["sensitivity_without_transport_errors"] = q1.paired(q1.as_rows(treated, True),
                                                                        q1.as_rows(control, True))
    return {"success_pct": {n: q1.rate(c["trials"]) for n, c in conditions.items()} | {"C2": q1.rate(c2["trials"])},
            "contrasts": contrasts}


# ---------- mechanisms ----------

def reasoning_profile(trials):
    steps = [s for t in trials for s in q1.calls(t)]
    texts = [s.get("reasoning") or "" for s in steps]
    ms = [t["ms"] for t in trials]
    return {"calls": len(steps),
            "turns_over_2048_pct": round(100 * sum((s.get("output_tokens") or 0) > 2048 for s in steps) / len(steps), 2),
            "hesitation_words_per_call": round(sum(len(HESITATION.findall(x)) for x in texts) / len(steps), 2),
            "ambiguity_calls_pct": round(100 * sum(bool(AMBIGUITY.search(x)) for x in texts) / len(steps), 2),
            "evaluator_calls_pct": round(100 * sum(bool(EVALUATOR.search(x)) for x in texts) / len(steps), 2),
            "p50_s": round(float(np.median(ms)) / 1000, 1), "p95_s": round(float(np.quantile(ms, 0.95)) / 1000, 1)}


def kind(t):
    return "write" if t["annotations"].get("reference_actions", 0) > 0 else "read_only"


def m1_m2_framing(conditions, c2):
    s, c = conditions["S"]["trials"], c2["trials"]
    out = {"M1": {"S": reasoning_profile(s), "C2": reasoning_profile(c)},
           "M2": {"failures": {"S": dict(Counter(q1.failure_kind(t) for t in s)),
                               "C2": dict(Counter(q1.failure_kind(t) for t in c))},
                  "by_kind": {k: {"S": q1.rate([t for t in s if kind(t) == k]), "C2": q1.rate([t for t in c if kind(t) == k]),
                                  "S_minus_C2": q1.paired(q1.as_rows([t for t in s if kind(t) == k]),
                                                          q1.as_rows([t for t in c if kind(t) == k]))}
                              for k in ("read_only", "write")},
                  "tasks_where_thinking_hurt_in_q1": {
                      "S_successes": sum(ok(t) for t in s if t["case"] in THINKING_HURTS),
                      "C2_successes": sum(ok(t) for t in c if t["case"] in THINKING_HURTS),
                      "trials_each": sum(t["case"] in THINKING_HURTS for t in s)}}}
    return out


def proposal_key(step):
    """The vote key of research_workbench.Workbench.ensemble_turn, without the tool-schema check."""
    directive, value = tool_output(step.get("text") or "", allow_plain_final=step.get("finish") != "length")
    if not directive:
        return None
    if directive == "CALL":
        if not isinstance(value, dict):
            return None
        value = {"name": value.get("name"), "args": value.get("args")}
    return json.dumps([directive, value], sort_keys=True, ensure_ascii=False)


def ensemble_turns(t):
    turns = defaultdict(list)
    for s in q1.calls(t):
        if s.get("role") in ("action-candidate", "action-coordinator"):
            turns[s.get("workbench_turn")].append(s)
    return turns


def m3_ensembles(conditions):
    out = {}
    for name in ENSEMBLES:
        if name not in conditions:
            continue
        steps = [s for t in conditions[name]["trials"] for s in q1.calls(t)]
        unanimous = total = overrides = with_majority = 0
        override_success = []
        for t in conditions[name]["trials"]:
            overridden = False
            for turn in ensemble_turns(t).values():
                candidates = [s for s in turn if s.get("role") == "action-candidate"]
                if len(candidates) != 3:
                    continue
                total += 1
                keys = [proposal_key(s) for s in candidates]
                if None not in keys and len(set(keys)) == 1:
                    unanimous += 1
                coordinator = [s for s in turn if s.get("role") == "action-coordinator"]
                # A majority needs two identical proposals out of three. Until 2026-12-12 the first of three distinct
                # proposals counted as the majority, which turned almost every split turn into an override.
                majority = Counter(k for k in keys if k).most_common(1)
                if majority and majority[0][1] >= 2:
                    with_majority += 1
                    if coordinator and coordinator[0].get("selected_action") and proposal_key(coordinator[0]) != majority[0][0]:
                        overrides += 1
                        overridden = True
            if overridden:
                override_success.append(ok(t))
        out[name] = {"truncated_calls_pct": round(100 * sum(s.get("finish") == "length" for s in steps) / len(steps), 2),
                     "invalid_candidate_pct": round(100 * sum(s.get("valid_output") is False for s in steps) / len(steps), 2),
                     "unanimous_turns_pct": round(100 * unanimous / max(1, total), 1),
                     "majority_turns_pct": round(100 * with_majority / max(1, total), 1), "turns": total}
        if name == "W":
            out[name]["coordinator_overrides_of_a_majority"] = overrides
            out[name]["trials_with_an_override"] = len(override_success)
            out[name]["success_pct_of_trials_with_an_override"] = (round(100 * float(np.mean(override_success)), 1)
                                                                    if override_success else None)
    return out


def m4_failures(conditions):
    return {n: dict(Counter(q1.failure_kind(t) for t in (seed(c["trials"]) if n in ("R", "S") else c["trials"])))
            for n, c in conditions.items()}


def m5_cost(conditions, c2):
    out = {}
    for name, c in list(conditions.items()) + [("C2", c2)]:
        trials = c["trials"]
        steps = [s for t in trials for s in q1.calls(t)]
        wins = max(1, sum(map(ok, trials)))
        prompt = sum(s.get("input_tokens") or 0 for s in steps)
        generated = sum(map(q1.generated, trials))
        uncached = prompt - sum(s.get("cached_input_tokens") or 0 for s in steps)
        ms = [t["ms"] for t in trials]
        out[name] = {"tokens_per_trial": round((prompt + generated) / len(trials)),
                     "generated_per_trial": round(generated / len(trials)), "calls_per_trial": round(len(steps) / len(trials), 2),
                     "tokens_per_success": round((prompt + generated) / wins), "uncached_input_per_success": round(uncached / wins),
                     "p50_s": round(float(np.median(ms)) / 1000, 1), "p95_s": round(float(np.quantile(ms, 0.95)) / 1000, 1)}
    return out


def m6_cross(conditions, c2, ensembles):
    out = {f"{n} - C2 (seed 42)": q1.paired(q1.as_rows(conditions[n]["trials"]), q1.as_rows(seed(c2["trials"])))
           for n in ENSEMBLES if n in conditions}
    if ensembles:
        december = defaultdict(list)
        for row in map(json.loads, Path(ensembles).read_text().splitlines()):
            december[row["condition"]].append({"case": row["case"], "repetition": 42, "group": row["group"],
                                               "family": row["family"],
                                               "correct": str(row["correct"]) == "True" and str(row["error"]) != "True"})
        for name, arm in (("V", "vote"), ("W", "swarm")):
            if name in conditions and arm in december:
                out[f"{name} (4096) - December {arm} (1024), 317 tasks"] = q1.paired(
                    q1.as_rows(conditions[name]["trials"]), december[arm])
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--q1", required=True, help="Raw Q1 run directory holding C2-*.jsonl")
    parser.add_argument("--ensembles", help="December WorkBench ensemble trials, for M6")
    parser.add_argument("--out")
    parser.add_argument("--skip-gates", action="store_true")
    args = parser.parse_args()
    conditions = load(args.run, "[RSVW]-*.jsonl")
    c2 = load(args.q1, "C2-*.jsonl")["C2"]
    report = {"gates": gates(conditions, c2)}
    if not report["gates"]["ok"] and not args.skip_gates:
        print(json.dumps(report, indent=1, default=str))
        print("Gates failed: analysis not run.", file=sys.stderr)
        return 1
    cross = report["gates"]["cross_campaign_contrasts_confirmatory"]
    report["confirmatory"] = confirmatory(conditions, c2, cross)
    report["mechanisms"] = {**m1_m2_framing(conditions, c2), "M3_ensembles": m3_ensembles(conditions),
                            "M4_failures": m4_failures(conditions), "M5_cost": m5_cost(conditions, c2),
                            "M6_cross_campaign": m6_cross(conditions, c2, args.ensembles)}
    text = json.dumps(report, indent=1, ensure_ascii=False, default=str)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
