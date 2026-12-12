"""Exploratory analyses of Q2a, added after reading the pre-registered results (not in docs/ANALYSIS-PLAN-Q2A.md).

    python3 scripts/explore_q2a.py RUN_DIR --q1 Q1_RUN_DIR [--out exploration.json]

They describe and suggest; they do not prove. The question they follow: is the gain of Swarm over the agent alone
(B1) a property of Swarm, or of the single solo draw it was compared to?

X1  Swarm against each of the seven solo runs at 4,096 tokens (R, S × 3 seeds, C2 × 3 seeds), paired by task.
X2  Swarm − R by task kind and by family.
X3  The tasks Swarm wins: how often does the agent alone solve them across the seven solo runs?
X4  Swarm trials where the coordinator goes against a two-of-three candidate majority, against the others.
X5  Marginal cost of Swarm's extra successes over R.
X6  Swarm − R split by whether the Swarm trial met a turn with no two-of-three majority. On such a turn Vote keeps the
    first candidate, as a single draw would; the Swarm coordinator re-reads the three proposals against the observations.
    The split is post-treatment (it uses Swarm's own trajectory): descriptive only.
"""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_q1 as q1  # noqa: E402
import analyze_q2a as q2a  # noqa: E402


def rows_as_one_draw(trials):
    """Paired rows keyed by task only, so that runs with different seeds can be compared task by task."""
    return [{**r, "repetition": 0} for r in q1.as_rows(trials)]


def solo_runs(conditions, c2):
    runs = {"R (seed 42)": q2a.seed(conditions["R"]["trials"])}
    for value in (42, 1051, 2077):
        runs[f"S (seed {value})"] = q2a.seed(conditions["S"]["trials"], value)
        runs[f"C2 (seed {value})"] = q2a.seed(c2["trials"], value)
    return runs


def x1_against_each_solo_run(swarm, runs):
    out = {name: q1.paired(rows_as_one_draw(swarm), rows_as_one_draw(trials)) for name, trials in runs.items()}
    deltas = [v["delta_pp"] for v in out.values()]
    return {"runs": out, "delta_pp_range": [min(deltas), max(deltas)],
            "intervals_above_zero": sum(v["bootstrap_95_pp"][0] > 0 for v in out.values()),
            "solo_success_pct": {name: q1.rate(trials) for name, trials in runs.items()},
            "swarm_success_pct": q1.rate(swarm)}


def x2_by_kind_and_family(swarm, r):
    out = {"kind": {}, "family": {}}
    for k in ("read_only", "write"):
        w = [t for t in swarm if q2a.kind(t) == k]
        out["kind"][k] = {"W": q1.rate(w), "R": q1.rate([t for t in r if q2a.kind(t) == k]),
                          "W_minus_R": q1.paired(q1.as_rows(w), q1.as_rows([t for t in r if q2a.kind(t) == k]))}
    for family in sorted({t["family"] for t in swarm}):
        w = {t["case"]: q2a.ok(t) for t in swarm if t["family"] == family}
        s = {t["case"]: q2a.ok(t) for t in r if t["family"] == family}
        out["family"][family] = {"tasks": len(w), "W": round(100 * np.mean(list(w.values())), 1),
                                 "R": round(100 * np.mean(list(s.values())), 1),
                                 "wins": sum(w[c] and not s[c] for c in w), "losses": sum(s[c] and not w[c] for c in w)}
    return out


def x3_tasks_swarm_wins(swarm, r, runs):
    w = {t["case"]: q2a.ok(t) for t in swarm}
    s = {t["case"]: q2a.ok(t) for t in r}
    solo = defaultdict(list)
    for trials in runs.values():
        for t in trials:
            solo[t["case"]].append(q2a.ok(t))
    def profile(cases):
        rates = [float(np.mean(solo[c])) for c in cases]
        return {"tasks": len(cases), "solo_success_pct_across_7_runs": round(100 * float(np.mean(rates)), 1) if rates else None,
                "never_solved_by_solo": sum(r == 0 for r in rates), "solved_by_solo_in_4_or_more_runs": sum(r >= 4 / 7 for r in rates),
                "cases": sorted(cases)}
    wins = [c for c in w if w[c] and not s[c]]
    losses = [c for c in w if s[c] and not w[c]]
    failed_by_swarm = [c for c in w if not w[c]]
    return {"swarm_wins_over_R": profile(wins), "swarm_losses_to_R": profile(losses),
            "tasks_swarm_fails": profile(failed_by_swarm),
            "tasks_swarm_solves_that_solo_never_solves": sorted(c for c in w if w[c] and not any(solo[c]))}


def x4_overrides(swarm):
    with_override, without = [], []
    for t in swarm:
        overridden = False
        for turn in q2a.ensemble_turns(t).values():
            candidates = [s for s in turn if s.get("role") == "action-candidate"]
            coordinator = [s for s in turn if s.get("role") == "action-coordinator"]
            if len(candidates) != 3 or not coordinator or not coordinator[0].get("selected_action"):
                continue
            keys = [k for k in (q2a.proposal_key(s) for s in candidates) if k]
            top = max(set(keys), key=keys.count) if keys else None
            if top and keys.count(top) >= 2 and q2a.proposal_key(coordinator[0]) != top:
                overridden = True
        (with_override if overridden else without).append(q2a.ok(t))
    return {"trials_with_an_override": len(with_override), "success_pct_with": round(100 * float(np.mean(with_override)), 1),
            "trials_without": len(without), "success_pct_without": round(100 * float(np.mean(without)), 1)}


def x5_marginal_cost(swarm, r):
    def totals(trials):
        steps = [s for t in trials for s in q1.calls(t)]
        return {"successes": sum(map(q2a.ok, trials)),
                "tokens": sum(s.get("input_tokens") or 0 for s in steps) + sum(map(q1.generated, trials)),
                "generated": sum(map(q1.generated, trials)), "seconds": sum(t["ms"] for t in trials) / 1000}
    w, s = totals(swarm), totals(r)
    extra = w["successes"] - s["successes"]
    return {"extra_successes": extra, "tokens_per_extra_success": round((w["tokens"] - s["tokens"]) / extra) if extra > 0 else None,
            "generated_per_extra_success": round((w["generated"] - s["generated"]) / extra) if extra > 0 else None,
            "seconds_per_extra_success": round((w["seconds"] - s["seconds"]) / extra) if extra > 0 else None,
            "tokens_ratio": round(w["tokens"] / s["tokens"], 2)}


def x6_split_turns(swarm, vote, r):
    def has_split(t):
        for turn in q2a.ensemble_turns(t).values():
            candidates = [s for s in turn if s.get("role") == "action-candidate"]
            keys = [k for k in (q2a.proposal_key(s) for s in candidates) if k]
            if len(candidates) == 3 and (not keys or max(keys.count(k) for k in keys) < 2):
                return True
        return False
    out = {}
    for name, trials in (("W", swarm), ("V", vote)):
        split = {t["case"] for t in trials if has_split(t)}
        out[name] = {}
        for label, keep in (("with_a_split_turn", True), ("without", False)):
            mine = [t for t in trials if (t["case"] in split) == keep]
            base = [t for t in r if (t["case"] in split) == keep]
            out[name][label] = {"tasks": len(mine), name: q1.rate(mine), "R": q1.rate(base),
                                f"{name}_minus_R": q1.paired(q1.as_rows(mine), q1.as_rows(base))}
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--q1", required=True)
    parser.add_argument("--out")
    args = parser.parse_args()
    conditions = q2a.load(args.run, "[RSVW]-*.jsonl")
    c2 = q2a.load(args.q1, "C2-*.jsonl")["C2"]
    swarm, r = conditions["W"]["trials"], q2a.seed(conditions["R"]["trials"])
    runs = solo_runs(conditions, c2)
    report = {"X1_swarm_vs_each_solo_run": x1_against_each_solo_run(swarm, runs),
              "X1b_vote_vs_each_solo_run": x1_against_each_solo_run(conditions["V"]["trials"], runs),
              "X2_swarm_minus_R_by_kind_and_family": x2_by_kind_and_family(swarm, r),
              "X3_tasks": x3_tasks_swarm_wins(swarm, r, runs), "X4_coordinator_overrides": x4_overrides(swarm),
              "X5_marginal_cost": x5_marginal_cost(swarm, r),
              "X6_split_turns": x6_split_turns(swarm, conditions["V"]["trials"], r)}
    text = json.dumps(report, indent=1, ensure_ascii=False, default=str)
    if args.out:
        Path(args.out).write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
