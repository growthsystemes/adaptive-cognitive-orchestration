"""Export the publishable Q2a results: one compact row per trial and one CSV line per condition.

    python3 scripts/export_q2a.py RUN_DIR OUT_DIR

The raw traces (prompts, reasoning, replies) stay out of the repository; they are regenerated with
scripts/run_campaign.sh. The export keeps what the analyses need to be checked case by case. Same row format as Q1.
"""
import csv
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import analyze_q1 as q1  # noqa: E402
import analyze_q2a as q2a  # noqa: E402
from export_q1 import export_trial  # noqa: E402

LABELS = {"R": "solo-4096", "S": "solo-4096-neutral", "V": "vote-4096", "W": "swarm-4096"}


def main():
    run, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    conditions = q2a.load(run, "[RSVW]-*.jsonl")
    rows = [export_trial(n, t) for n, c in conditions.items() for t in c["trials"]]
    with open(out / "trials.jsonl", "w") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    base = q1.as_rows(q2a.seed(conditions["R"]["trials"]))
    fields = ("condition", "label", "trials", "correct", "success_pct", "wins_vs_R", "losses_vs_R", "delta_pp_vs_R",
              "ci95_low_pp", "ci95_high_pp", "no_final_answer", "wrong_side_effects", "closed_with_wrong_state",
              "calls_per_trial", "truncated_call_pct", "input_tokens_per_trial", "cached_input_share",
              "output_tokens_per_trial", "reasoning_tokens_per_trial", "p50_s", "p95_s")
    with open(out / "summary.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for name in conditions:
            mine = [r for r in rows if r["condition"] == name]
            vs = q1.paired(q1.as_rows(conditions[name]["trials"]), base) if name != "R" else None
            calls = sum(r["model_calls"] for r in mine)
            prompt = sum(r["input_tokens"] for r in mine)
            writer.writerow({
                "condition": name, "label": LABELS[name], "trials": len(mine), "correct": sum(r["correct"] for r in mine),
                "success_pct": q1.rate(conditions[name]["trials"]),
                "wins_vs_R": vs and vs["wins"], "losses_vs_R": vs and vs["losses"], "delta_pp_vs_R": vs and vs["delta_pp"],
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
