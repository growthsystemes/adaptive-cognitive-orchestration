"""Summarise a v2 pilot: trace completeness, truncation handling and outcomes per condition.

    python3 scripts/pilot_report.py RUN_DIR [--december results/2026-12-08/trials.jsonl]

RUN_DIR holds one research.py output per condition (C*.jsonl) and server-metrics.jsonl.
"""
import argparse
import glob
import json
from pathlib import Path
from statistics import mean, median

REQUIRED = ("reasoning", "reasoning_tokens", "started_at", "prompt_sha256", "request_seed", "response_id",
            "system_fingerprint", "workbench_turn", "attempt", "finish", "input_tokens", "output_tokens")


def load(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    return rows[0], [r for r in rows if r.get("type") == "trial"]


def condition(name, header, trials, december):
    steps = [s for t in trials for s in t["steps"]]
    calls = [s for s in steps if "error" not in s]
    thinking = header["thinking"]
    missing = {f: sum(f not in s for s in calls) for f in REQUIRED}
    if thinking:
        missing["reasoning_text"] = sum(not s.get("reasoning") for s in calls if s.get("finish") == "stop")
    if header.get("logprobs"):
        missing["logprobs"] = sum(s.get("logprobs") is None for s in calls)
    consistent = sum(
        s["output_tokens"] == s["reasoning_tokens"] + 1 + s["logprobs"]["answer"]["tokens"] + 1
        for s in calls if thinking and s.get("finish") == "stop" and s.get("logprobs")
        and s["logprobs"].get("answer") and s.get("reasoning_tokens"))
    truncated = [s for s in calls if s.get("finish") == "length"]
    stopped = sum(1 for t in trials if t["answer"] is None or (isinstance(t["answer"], dict) and t["answer"].get("final") is None))
    bytes_per_call = sum(len(json.dumps(t)) for t in trials) / max(1, len(steps))
    row = {
        "condition": name, "trials": len(trials), "correct": sum(bool(t["correct"]) for t in trials),
        "calls": len(steps), "calls_per_trial": round(len(steps) / max(1, len(trials)), 2),
        "transport_errors": len(steps) - len(calls),
        "truncated_calls": len(truncated), "empty_truncated": sum(not s["text"].strip() for s in truncated),
        "discarded_truncations": sum(bool(s.get("discarded_truncation")) for s in calls),
        "format_repairs": sum(bool(s.get("format_error")) for s in calls),
        "no_final_answer": stopped,
        "output_tokens_median": median(s["output_tokens"] for s in calls) if calls else None,
        "reasoning_share": round(sum(s.get("reasoning_tokens") or 0 for s in calls)
                                 / max(1, sum(s["output_tokens"] for s in calls)), 3),
        "trial_seconds_median": round(median(t["ms"] for t in trials) / 1000, 1) if trials else None,
        "trace_bytes_per_call": round(bytes_per_call),
        "missing_fields": {k: v for k, v in missing.items() if v},
        "token_accounting_consistent": consistent,
    }
    if december:
        same = [t for t in trials if t["case"] in december]
        row["december_solo_on_same_cases"] = sum(december[t["case"]] for t in same)
        row["same_cases"] = len(same)
    return row


def cache_share(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    rows = [r for r in rows if "prefix_queries" in r]
    if len(rows) < 2:
        return None
    first, last = rows[0], rows[-1]
    queries = last["prefix_queries"] - first["prefix_queries"]
    return {"window_s": round(last["time"] - first["time"]),
            "prefix_cache_hit_share": round((last["prefix_hits"] - first["prefix_hits"]) / queries, 3) if queries else None,
            "max_running": max(r.get("running", 0) for r in rows), "max_waiting": max(r.get("waiting", 0) for r in rows),
            "mean_generation_tokens_per_s": round((last["generation_tokens"] - first["generation_tokens"])
                                                  / max(1, last["time"] - first["time"]), 1)}


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("run")
    parser.add_argument("--december")
    args = parser.parse_args()
    december = None
    if args.december:
        december = {r["case"]: bool(r["correct"]) for r in map(json.loads, Path(args.december).read_text().splitlines())
                    if r.get("dataset") == "workbench" and r.get("condition") == "solo"}
    report = {"conditions": []}
    for path in sorted(glob.glob(str(Path(args.run) / "*.jsonl"))):
        if Path(path).name == "server-metrics.jsonl":
            continue
        header, trials = load(path)
        report["conditions"].append(condition(Path(path).stem, header, trials, december))
    metrics = Path(args.run) / "server-metrics.jsonl"
    if metrics.exists():
        report["server"] = cache_share(metrics)
    print(json.dumps(report, indent=1, ensure_ascii=False))


if __name__ == "__main__":
    main()
