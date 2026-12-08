"""Import already graded SWE-bench Verified and Terminal-Bench results as JSONL."""

import argparse
from collections import Counter
import json
import math
from pathlib import Path

from research_data import file_hash


def swebench(path):
    report = json.loads(path.read_text(encoding="utf-8"))
    statuses = {
        "resolved_ids": "resolved", "unresolved_ids": "unresolved", "error_ids": "error",
        "empty_patch_ids": "empty_patch", "incomplete_ids": "missing",
    }
    seen = set()
    for field, status in statuses.items():
        ids = report.get(field, [])
        if not isinstance(ids, list):
            raise ValueError(f"{field} must be a list of IDs")
        for case in ids:
            if not isinstance(case, str) or not case or case in seen:
                raise ValueError("Invalid or repeated SWE-bench instance ID")
            seen.add(case)
            yield dict(case=case, verdict=status, score=int(status == "resolved"))
    if len(seen) != report["total_instances"]:
        raise ValueError("SWE-bench verdicts do not account for all reported instances")


def terminalbench(root):
    files = {path.parent: path for path in root.glob("*/trial_result.json")}
    files.update({path.parent: path for path in root.glob("*/result.json")})
    for path in sorted(files.values()):
        report = json.loads(path.read_text(encoding="utf-8"))
        if report.get("schema_version", 1) != 1:
            raise ValueError(f"Unknown Harbor trial schema in {path}")
        if "task_name" not in report or "trial_name" not in report:
            raise ValueError(f"Expected a Harbor trial result in {path}")
        rewards = (report.get("verifier_result") or {}).get("rewards") or {}
        reward = rewards.get("reward")
        if reward is not None and (type(reward) not in (int, float) or not math.isfinite(reward)):
            raise ValueError(f"Invalid Harbor reward in {path}")
        error = (report.get("exception_info") or {}).get("exception_type")
        status = "error" if error else "graded" if reward is not None else "missing"
        yield dict(case=report["task_name"], trial=report["trial_name"], task_sha256=report.get("task_checksum"),
                   verdict=status, score=reward if status == "graded" else 0,
                   source_sha256=file_hash(path))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=("swebench-verified", "terminalbench"))
    parser.add_argument("--source", type=Path, required=True, help="SWE-bench results.json or a Harbor job directory")
    parser.add_argument("--dataset-version", required=True, help="Version or immutable revision of the evaluated data")
    parser.add_argument("--condition", required=True, help="Name of the already executed evaluation configuration")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.dataset == "swebench-verified":
        rows = list(swebench(args.source))
        digest = file_hash(args.source)
    else:
        rows = list(terminalbench(args.source))
        digest = None
    keys = [(row["case"], row.get("trial")) for row in rows]
    if not keys or len(set(keys)) != len(keys):
        raise ValueError("Expected distinct graded trial IDs")
    totals = Counter(row["verdict"] for row in rows)
    common = dict(dataset=args.dataset, dataset_version=args.dataset_version, condition=args.condition)
    with args.out.open("x", encoding="utf-8", newline="\n") as out:
        def emit(row):
            print(json.dumps({**common, **row}), file=out)

        emit(dict(type="run", experiment="qwen-swarm-external-v1", source_sha256=digest, trials=len(rows)))
        for row in rows:
            emit(dict(type="trial", **row))
        emit(dict(type="summary", n=len(rows), verdicts=totals, mean_score=sum(r["score"] for r in rows) / len(rows)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
