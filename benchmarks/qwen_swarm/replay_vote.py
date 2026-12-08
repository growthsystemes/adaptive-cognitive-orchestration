from functools import partial
import json

import benchmark
import research_data
from research import Prompt, PublicSession, paired_metric_deltas
from research_scores import musique_score, taskbench_score


def replay(trace, cache):
    with trace.open(encoding="utf-8") as file:
        header = json.loads(next(file))
        if header["dataset"] == "workbench":
            raise ValueError("WorkBench vote requires its own live trajectory; run workbench --arms vote")
        baseline = {}
        swarm = {}
        for line in file:
            row = json.loads(line)
            if row["type"] != "trial" or row["condition"] not in ("solo", "swarm"):
                continue
            key = row["case"], row["seed"]
            condition = baseline if row["condition"] == "solo" else swarm
            if row["error"] or key in condition:
                raise ValueError(f"{row['condition']} has a failed or duplicate trial: {key}")
            condition[key] = row

    dataset = header["dataset"]
    case_ids = set(header["case_ids"])
    selected = research_data.load(cache, dataset, header["split"], None, header["sample_seed"])
    cases = {case.id: case for case in selected if case.id in case_ids}
    expected = {(case_id, seed) for case_id in case_ids for seed in header["seeds"]}
    if cases.keys() != case_ids or baseline.keys() != expected or swarm.keys() != expected:
        raise ValueError("Selected cases, Solo trials and Swarm trials must match the run manifest")

    scorer = (taskbench_score if dataset == "taskbench" else
              partial(musique_score, format_diagnostics=header.get("quality_contracts", False)))
    session = PublicSession(Prompt(dataset, "", "", False), None, header["sample_seed"])
    votes = []
    reused_calls = 0
    for (case_id, seed), trial in swarm.items():
        candidates = trial["candidates"]
        steps = [step for step in trial["steps"] if step["role"] == "candidate"]
        if len(steps) != 3 or len(candidates or []) != len(steps):
            raise ValueError(f"Expected three recorded Swarm candidates: {(case_id, seed)}")
        answer = session.vote([candidate["answer"] for candidate in candidates])
        correct, metrics = scorer(answer, cases[case_id].gold)
        reused_calls += len(steps)
        votes.append({
            "case": case_id, "seed": seed, "repetition": trial["repetition"],
            "group": trial["group"], "family": trial["family"], "answer": answer,
            "correct": correct, "metrics": metrics, "error": False,
            "input_tokens": sum(step["input_tokens"] for step in steps),
            "output_tokens": sum(step["output_tokens"] for step in steps),
        })

    return {
        "dataset": dataset, "condition": "vote", "source_trace": trace.name,
        "selection_sha256": header["selection_sha256"], "cases": len(cases),
        "trials": len(votes), "correct": sum(row["correct"] for row in votes),
        "additional_inference_calls": 0, "reused_candidate_calls": reused_calls,
        "input_tokens_reused": sum(row["input_tokens"] for row in votes),
        "output_tokens_reused": sum(row["output_tokens"] for row in votes),
        "vs_solo": benchmark.paired_results(votes, baseline.values(), cluster="group"),
        "vs_swarm": benchmark.paired_results(votes, swarm.values(), cluster="group"),
        "metric_deltas_vs_swarm": paired_metric_deltas(votes, swarm.values()),
        "predictions": votes,
    }


if __name__ == "__main__":
    import argparse
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Score the deterministic vote over a Swarm run's candidates.")
    parser.add_argument("trace", type=Path)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    result = replay(args.trace, args.cache)
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(result, output, ensure_ascii=False, indent=2)
        output.write("\n")
