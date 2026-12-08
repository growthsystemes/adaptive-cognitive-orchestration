#!/usr/bin/env python3
"""Export numeric results and case identifiers from the reference campaign."""

import argparse
from collections import Counter
import csv
import itertools
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "benchmarks/qwen_swarm"))
from research import Prompt, PublicSession

DATASETS = ("taskbench", "musique-ans", "workbench")
METRICS = (
    "node_f1", "edge_f1", "parameter_f1", "step_token_f1", "sufficiency", "answer_em", "answer_f1",
    "support_f1", "diagnostic_prefix_answer_em", "diagnostic_answer_note", "state_matches", "terminal",
    "side_effects", "candidate_oracle", "candidate_loss", "candidate_gain",
)
ANNOTATIONS = ("nodes", "edges", "depth", "width", "density", "shape", "domains", "reference_actions")


def export_trial(dataset, row, session):
    fields = ("case", "group", "family", "seed", "condition", "correct", "error", "input_tokens", "output_tokens")
    record = {field: row[field] for field in fields}
    record["dataset"] = dataset
    record["metrics"] = {key: value for key, value in row["metrics"].items() if key in METRICS}
    record["duration_ms"] = row.get("ms")
    steps = row.get("steps")
    record["model_calls"] = len(steps) if steps is not None else 3
    if "annotations" in row:
        record["structure"] = {key: value for key, value in row["annotations"].items() if key in ANNOTATIONS}
    if candidates := row.get("candidates"):
        record["candidate_correct"] = [candidate["correct"] for candidate in candidates]
    if row["condition"] == "swarm" and dataset != "workbench":
        ballots = Counter(session.vote_key(candidate["answer"]) for candidate in candidates
                          if candidate["answer"] is not None)
        coordinator, = (step for step in steps if step["role"] == "coordinator")
        record["vote_agreement"] = max(ballots.values(), default=0)
        record["coordinator_tokens"] = coordinator["input_tokens"] + coordinator["output_tokens"]
        record["coordinator_valid"] = coordinator["valid_output"]
    if dataset == "workbench":
        reviews = [step["write_review"] for step in steps if "write_review" in step]
        record["write_reviews"] = len(reviews)
        record["write_approvals"] = sum(review["approved"] for review in reviews)
        verification_calls = [step for step in steps if step["role"] == "write-verifier"]
        record["write_review_input_tokens"] = sum(step["input_tokens"] for step in verification_calls)
        record["write_review_output_tokens"] = sum(step["output_tokens"] for step in verification_calls)
        record["verification_limit_blocks"] = sum(bool(step.get("verification_limit")) for step in steps)
    return record


def summarize(dataset, condition, records, scores):
    counts = len(records)
    input_tokens = sum(row["input_tokens"] for row in records)
    output_tokens = sum(row["output_tokens"] for row in records)
    exact = sum(row["correct"] for row in records)
    paired = scores.get("vs_solo") or {}
    metrics = {key: round(sum(row["metrics"][key] for row in records) / counts, 8)
               for key in METRICS if all(key in row["metrics"] for row in records)}
    columns = {
        "dataset": dataset, "configuration": condition, "cases": counts, "exact": exact,
        "exact_percent": round(100 * exact / counts, 4), "input_tokens": input_tokens, "output_tokens": output_tokens,
        "tokens_per_case": round((input_tokens + output_tokens) / counts, 2),
        "model_calls_per_case": round(sum(row["model_calls"] for row in records) / counts, 4),
        "p50_ms": scores.get("p50_ms"), "p95_ms": scores.get("p95_ms"),
        "wins_vs_solo": paired.get("wins"), "losses_vs_solo": paired.get("losses"),
        "delta_pp_vs_solo": paired.get("delta_pp"),
    }
    columns["ci95_low_pp"], columns["ci95_high_pp"] = paired.get("bootstrap_95_pp", (None, None))
    return {**columns, **metrics}


def read_run(dataset, path, manifest, suffix):
    session = PublicSession(Prompt(dataset, "", "", False), None, manifest["sample_seed"])
    stem = f"{dataset}{suffix}.jsonl"
    with (path / stem).open(encoding="utf-8") as source:
        header = json.loads(next(source))
        for field in ("dataset", "selection_sha256", "case_ids", "group_ids", "conditions"):
            if header[field] != manifest[field]:
                raise ValueError(f"{stem}: unexpected {field}")
        results = [json.loads(line) for line in source]
    rows = [export_trial(dataset, row, session) for row in results if row["type"] == "trial"]
    scores = {row["condition"]: row for row in results if row["type"] == "summary" and row["dimension"] is None}
    expected = set(itertools.product(manifest["case_ids"], manifest["seeds"], manifest["conditions"]))
    received = {(row["case"], row["seed"], row["condition"]) for row in rows}
    if expected != received or len(rows) != len(expected) or any(row["error"] for row in rows):
        raise ValueError(f"{stem}: incomplete or failed campaign")
    for arm in manifest["conditions"]:
        subset = [row for row in rows if row["condition"] == arm]
        if sum(row["correct"] for row in subset) != scores[arm]["correct"]:
            raise ValueError(f"{stem}: summary mismatch for {arm}")
    if dataset != "workbench":
        vote = json.loads((path / f"{dataset}-vote.json").read_text(encoding="utf-8"))
        vote_rows = [export_trial(dataset, dict(row, condition="vote"), session) for row in vote["predictions"]]
        lookup = {row["case"] for row in vote_rows}
        if (vote["selection_sha256"] != manifest["selection_sha256"] or lookup != set(manifest["case_ids"])
                or len(vote_rows) != len(lookup) or any(row["error"] for row in vote_rows)
                or sum(row["correct"] for row in vote_rows) != vote["correct"]):
            raise ValueError(f"{dataset}: vote results do not match the fixed selection")
        rows.extend(vote_rows)
        scores["vote"] = {"vs_solo": vote["vs_solo"]}
    return rows, scores


def conditional_synthesis(rows):
    swarm = {row["case"]: row for row in rows if row["condition"] == "swarm"}
    vote = {row["case"]: row for row in rows if row["condition"] == "vote"}
    unanimous = {case for case, row in swarm.items() if row["vote_agreement"] == 3}
    return {
        "cases": len(swarm), "unanimous_cases": len(unanimous),
        "unanimous_vote_correct": sum(vote[case]["correct"] for case in unanimous),
        "exact_swarm": sum(row["correct"] for row in swarm.values()),
        "exact_with_unanimity_stop": sum((vote[case] if case in unanimous else row)["correct"]
                                          for case, row in swarm.items()),
        "changed_exact_verdicts": sum(vote[case]["correct"] != swarm[case]["correct"] for case in unanimous),
        "swarm_tokens": sum(row["input_tokens"] + row["output_tokens"] for row in swarm.values()),
        "tokens_saved": sum(swarm[case]["coordinator_tokens"] for case in unanimous),
        "cases_with_exact_candidate": sum(any(row["candidate_correct"]) for row in swarm.values()),
        "swarm_exact_without_exact_candidate": sum(row["correct"] and not any(row["candidate_correct"])
                                                   for row in swarm.values()),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--traces", required=True, type=Path, help="Directory with complete run traces and vote exports")
    parser.add_argument("--trace-suffix", default="", help="Trace filename suffix before .jsonl, e.g. -002")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    plan = json.loads((ROOT / "datasets/2026-12-08.json").read_text(encoding="utf-8"))
    trials, summary, diagnostics = [], [], {}
    for dataset in DATASETS:
        rows, scores = read_run(dataset, args.traces, plan["manifests"][dataset], args.trace_suffix)
        trials.extend(rows)
        for condition, aggregates in scores.items():
            subset = [row for row in rows if row["condition"] == condition]
            summary.append(summarize(dataset, condition, subset, aggregates))
        if dataset != "workbench":
            diagnostics[dataset] = conditional_synthesis(rows)
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "trials.jsonl").open("w", encoding="utf-8") as output:
        for row in trials:
            output.write(json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n")
    columns = [key for key in summary[0] if key not in METRICS] + list(METRICS)
    with (args.out / "summary.csv").open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(summary)
    (args.out / "diagnostics.json").write_text(json.dumps(diagnostics, indent=2) + "\n", encoding="utf-8")
    print(f"Exported {len(trials)} trial rows, including {sum(row['condition'] == 'vote' for row in trials)} offline votes.")


if __name__ == "__main__":
    main()
