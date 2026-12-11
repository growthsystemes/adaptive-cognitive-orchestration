"""Export the publishable Q1 results: one compact row per trial and one CSV line per condition.

    python3 scripts/export_q1.py RUN_DIR OUT_DIR

The raw traces (prompts, reasoning, replies) stay out of the repository: they weigh 336 MB and are regenerated
with scripts/run_campaign.sh. The export keeps what the analyses need to be checked case by case.
"""
import csv
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_q1 as q1  # noqa: E402

LABELS = {"C0": "1024-reformat", "C1": "1024-resample", "C2": "4096-reformat", "C3": "4096-resample",
          "C4": "nothink-1024-reformat"}


def export_trial(name, t):
    steps = q1.calls(t)
    return {"case": t["case"], "group": t["group"], "family": t["family"], "seed": t["seed"], "condition": name,
            "correct": bool(t["correct"]), "error": bool(t["error"]), "outcome": q1.failure_kind(t),
            "metrics": t.get("metrics"), "structure": t.get("annotations"),
            "duration_ms": t["ms"], "model_calls": len(steps),
            "agent_turns": len({s.get("workbench_turn") for s in steps}),
            "input_tokens": sum(s.get("input_tokens") or 0 for s in steps),
            "cached_input_tokens": sum(s.get("cached_input_tokens") or 0 for s in steps),
            "output_tokens": sum(s.get("output_tokens") or 0 for s in steps),
            "reasoning_tokens": sum(s.get("reasoning_tokens") or 0 for s in steps),
            "longest_turn_output_tokens": max((s.get("output_tokens") or 0 for s in steps), default=0),
            "truncated_calls": sum(s.get("finish") == "length" for s in steps),
            "discarded_truncations": sum(bool(s.get("discarded_truncation")) for s in steps),
            "format_repairs": sum(bool(s.get("format_error")) for s in steps)}


def main():
    run, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    conditions = q1.load_run(run)
    rows = [export_trial(n, t) for n, c in conditions.items() for t in c["trials"]]
    with open(out / "trials.jsonl", "w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    base = q1.as_rows(conditions["C0"]["trials"])
    fields = ("condition", "label", "trials", "correct", "success_pct", "wins_vs_C0", "losses_vs_C0", "delta_pp_vs_C0",
              "ci95_low_pp", "ci95_high_pp", "no_final_answer", "wrong_side_effects", "closed_with_wrong_state",
              "calls_per_trial", "truncated_call_pct", "input_tokens_per_trial", "cached_input_share",
              "output_tokens_per_trial", "reasoning_tokens_per_trial", "p50_s", "p95_s")
    with open(out / "summary.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for name in conditions:
            mine = [r for r in rows if r["condition"] == name]
            vs = q1.paired(q1.as_rows(conditions[name]["trials"]), base) if name != "C0" else None
            calls = sum(r["model_calls"] for r in mine)
            prompt = sum(r["input_tokens"] for r in mine)
            writer.writerow({
                "condition": name, "label": LABELS[name], "trials": len(mine), "correct": sum(r["correct"] for r in mine),
                "success_pct": q1.rate(conditions[name]["trials"]),
                "wins_vs_C0": vs and vs["wins"], "losses_vs_C0": vs and vs["losses"], "delta_pp_vs_C0": vs and vs["delta_pp"],
                "ci95_low_pp": vs and vs["bootstrap_95_pp"][0], "ci95_high_pp": vs and vs["bootstrap_95_pp"][1],
                **{k: sum(r["outcome"] == k for r in mine) for k in ("no_final_answer", "wrong_side_effects",
                                                                    "closed_with_wrong_state")},
                "calls_per_trial": round(calls / len(mine), 2),
                "truncated_call_pct": round(100 * sum(r["truncated_calls"] for r in mine) / calls, 2),
                "input_tokens_per_trial": round(prompt / len(mine)),
                "cached_input_share": round(sum(r["cached_input_tokens"] for r in mine) / prompt, 3),
                "output_tokens_per_trial": round(np.mean([r["output_tokens"] for r in mine])),
                "reasoning_tokens_per_trial": round(np.mean([r["reasoning_tokens"] for r in mine])),
                "p50_s": round(float(np.median([r["duration_ms"] for r in mine])) / 1000, 1),
                "p95_s": round(float(np.quantile([r["duration_ms"] for r in mine], 0.95)) / 1000, 1)})


if __name__ == "__main__":
    main()
