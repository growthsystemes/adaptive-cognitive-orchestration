"""Paired Qwen Swarm campaign with five task families and a reserved holdout."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import redirect_stdout
from dataclasses import dataclass
from hashlib import sha256
import json
from pathlib import Path
import random
import sys
from time import perf_counter

import benchmark as bench


FAMILIES = ("stock", "process", "graph", "documents", "ontology")
DIFFICULTIES = ("simple", "intermediate", "complex")
TOOLS = ("ontology_get_instance", "ontology_get_instance_neighborhood", "knowledge_get_instance_evidence")
ALLOCATIONS = {"balanced": 25, "coordinator": 50}
SINGLES = ("direct-single", "hermes-single")
SWARMS = ("direct-central", "mixed-central")


@dataclass(frozen=True)
class Case:
    id: str
    family: str
    difficulty: str
    question: str
    answer: object
    lookup: dict | None = None


def documents(rng, level, slot):
    business = f"S{rng.randrange(110, 990)}"
    day = rng.randrange(12, 24)
    threshold = rng.randrange(64, 86)
    offset = rng.choice((0, 1, 4))
    status = ("approve", "hold", "abstain")[(level + slot) % 3]
    score = threshold + offset if status != "hold" else threshold - offset - 1
    records = [
        f"P1 POLICY for all suppliers, effective day {day-2}: approve from score {threshold}; otherwise hold.",
        f"I1 DIRECTORY on day {day}: supplier {business}, legal identity Northbay, active.",
        f"E1 AUDIT for {business} on day {day-1}, signed, score {score}.",
        f"E2 AUDIT for {business} on day {day}, unsigned, score {threshold+10}.",
    ]
    if status == "abstain":
        records[2] = f"E1 AUDIT for {business} on day {day-5}, signed, score {score}."
    if level >= 1:
        records.extend([
            f"P2 POLICY for all suppliers, effective day {day+1}: approve from score {threshold-10}.",
            f"E3 AUDIT for {business}-B on day {day}, signed, score {threshold+10}.",
            f"I2 DIRECTORY on day {day}: supplier {business}-B, legal identity Northbay East, active.",
        ])
    if level >= 2:
        records.extend([
            f"P0 POLICY for all suppliers, effective day {day-8}: approve from score {threshold+8}.",
            f"E4 AUDIT for {business} on day {day+2}, signed, score {threshold+10}.",
            f"E5 AUDIT for {business} on day {day-4}, signed, score {threshold+5}.",
        ])
    rng.shuffle(records)
    question = (f"Decide for supplier {business} as of day {day}. Use its exact directory ID and the latest "
                "policy effective by that day. Use the latest signed audit for that exact ID dated from "
                f"day {day-3} through day {day}, inclusive. Without one, abstain. Cite the applicable policy, "
                "the exact directory entry, and the qualifying audit if present. "
                "The answer is an object with decision ('approve', 'hold', 'abstain') and evidence (list of "
                "record identifiers).\n" + "\n".join(records))
    evidence = ["I1", "P1"] if status == "abstain" else ["E1", "I1", "P1"]
    return question, {"decision": status, "evidence": evidence}


def ontology(rng, level):
    entity = f"BX-{rng.randrange(1000, 9999)}"
    if level == 0:
        stage = rng.choice(("ready", "pending", "blocked"))
        return (f"Read the business record {entity}. Return its status as a JSON string.", stage,
                {"tool": TOOLS[0], "args": {"instanceId": entity},
                 "result": {"id": entity, "status": stage}})
    if level == 1:
        direction = rng.choice(("incoming", "outgoing"))
        edges = [{"otherId": f"PY-{i+1}", "state": rng.choice(("open", "closed"))}
                 for i in range(rng.randrange(4, 9))]
        return (f"Count the open {direction} relations exactly one hop from business record {entity}. "
                "Return an integer.", sum(edge["state"] == "open" for edge in edges),
                {"tool": TOOLS[1], "args": {"instanceId": entity, "direction": direction, "depth": 1},
                 "result": {"direction": direction, "edges": edges}})
    evidence = [{"id": f"DOC-{i+1}", "day": 5 + i, "signed": i % 2 == 0} for i in range(7)]
    cutoff = rng.randrange(7, 12)
    expected = max((item for item in evidence if item["signed"] and item["day"] <= cutoff), key=lambda x: x["day"])
    rng.shuffle(evidence)
    return (f"For business record {entity}, return the document ID of its newest signed piece of evidence "
            f"dated on or before day {cutoff}, as a JSON string.", expected["id"],
            {"tool": TOOLS[2], "args": {"instanceId": entity}, "result": {"documents": evidence}})


def corpus(split):
    slots = (0,) if split == "pilot" else (1, 2, 3)
    generators = {"stock": bench.stock_dense, "process": bench.process_dense, "graph": bench.graph_dense}
    for level, difficulty in enumerate(DIFFICULTIES):
        for slot in slots:
            for family in FAMILIES:
                key = f"{split}-{family}-{difficulty}-{slot+1}"
                rng = random.Random(f"qwen-swarm-campaign-v1/{key}")
                if family == "ontology":
                    question, answer, lookup = ontology(rng, level)
                elif family == "documents":
                    question, answer = documents(rng, level, slot)
                    lookup = None
                else:
                    question, answer = generators[family](rng, level)
                    lookup = None
                yield Case(key, family, difficulty, question, answer, lookup)


def tagged_json(text, tag):
    lines = text.strip().splitlines()
    prefix = f"{tag}: "
    if not lines or not lines[-1].strip().startswith(prefix):
        return None
    try:
        return json.loads(lines[-1].strip()[len(prefix):])
    except ValueError:
        return None


def validate_answer(raw, family):
    if family == "documents":
        if (isinstance(raw, dict) and set(raw) == {"decision", "evidence"}
                and raw["decision"] in ("approve", "hold", "abstain")
                and isinstance(raw["evidence"], list)
                and all(isinstance(item, str) for item in raw["evidence"])
                and len(set(raw["evidence"])) == len(raw["evidence"])):
            return {"decision": raw["decision"], "evidence": sorted(raw["evidence"])}
        return None
    if type(raw) is int and raw >= 0:
        return raw
    if family == "ontology" and isinstance(raw, str):
        return raw
    return None


def tool_call(raw, lookup):
    """The fixture backend exposes a read-only subset of the three named tools."""
    if not isinstance(raw, dict) or set(raw) != {"tool", "args"}:
        return None
    if raw["tool"] != lookup["tool"] or not isinstance(raw["args"], dict):
        return None
    if json.dumps(raw["args"], sort_keys=True) != json.dumps(lookup["args"], sort_keys=True):
        return None
    return lookup["result"]


def allocation(condition, budget, tools):
    parts = condition.split("-")
    tool_cap = 192 if tools else 0
    remaining = budget - tool_cap
    if len(parts) == 2:
        return tool_cap, [], remaining
    coordinator = remaining * ALLOCATIONS[parts[2]] // 100
    return tool_cap, bench.budgets(remaining - coordinator, 3), coordinator


TOOL_PROMPT = (
    'Select exactly one benchmark read-only tool. Return CALL: {"tool":"name","args":{...}} on the last line.\n'
    'ontology_get_instance(instanceId) reads properties of the record.\n'
    'ontology_get_instance_neighborhood(instanceId, direction, depth) reads relations; direction is '
    'incoming or outgoing and depth is an integer.\n'
    'knowledge_get_instance_evidence(instanceId) reads its documents and signatures.'
)


def final_contract(case):
    if case.family == "documents":
        value = "a JSON object with exactly the keys decision and evidence"
    elif case.family == "ontology" and case.difficulty != "intermediate":
        value = 'a single quoted JSON string, like "<value>", with no enclosing object or key'
    else:
        value = "a bare nonnegative integer, with no braces, key, unit or quotes"
    return f"Use compact working if necessary. On the last line write FINAL: followed by {value}."


def run_trial(case, condition, repetition, args, runtimes, pool):
    started = perf_counter()
    seed = args.seed + 1009 * repetition
    trace = []

    def step(runtime, stage, prompt, cap, offset):
        base = {"runtime": runtime, "role": stage, "cap": cap, "seed": seed + offset}
        try:
            text, metrics = runtimes[runtime](prompt, cap, seed + offset)
            return {**base, "text": text, **metrics}
        except Exception as exc:
            return {**base, "text": "", "error": bench.error_label(exc)}

    chooser = "hermes" if condition == "hermes-single" else "direct"
    adjudicator = "hermes" if condition.startswith(("hermes-", "mixed-")) else "direct"
    lookup_cap, workers, final_cap = allocation(condition, args.budget, case.lookup is not None)
    question = case.question
    output_contract = final_contract(case)
    selected, looked_up = None, None
    if case.lookup:
        trace.append(pool.submit(step, chooser, "tool-selection", f"{question}\n\n{TOOL_PROMPT}", lookup_cap, 8).result())
        selected = tagged_json(trace[-1]["text"], "CALL")
        looked_up = tool_call(selected, case.lookup)
        question = ("The requested read-only tool has already been executed. Use its result below as the data "
                    "source for the task.\nTool result: " + json.dumps(looked_up, ensure_ascii=True)
                    + f"\nTask: {question}\nIf the tool result is null, output FINAL: null.")

    if workers:
        roles = ("Derive independently from the data.", "Check filter boundaries and exceptions.",
                 "Check intermediate calculations or key evidence.")
        worker_jobs = [pool.submit(step, "direct", f"worker-{i+1}",
                                   f"{question}\n{role} Give compact evidence, then a candidate answer.\n{output_contract}",
                                   cap, i + 1)
                       for i, (role, cap) in enumerate(zip(roles, workers))]
        notes = [job.result() for job in worker_jobs]
        trace.extend(notes)
        question += "\nVerify these independent proposals against the source:\n" + "\n".join(
            f"Worker {i+1}: {note['text']}" for i, note in enumerate(notes))
    trace.append(pool.submit(step, adjudicator, "final", f"{question}\n{output_contract}", final_cap, 0).result())
    answer = validate_answer(tagged_json(trace[-1]["text"], "FINAL"), case.family)
    failed = any("error" in event for event in trace)
    correct = answer == case.answer and not failed and (case.lookup is None or looked_up is not None)
    return {"type": "trial", "condition": condition, "case": case.id, "family": case.family,
            "difficulty": case.difficulty, "repetition": repetition, "seed": seed, "expected": case.answer,
            "answer": answer, "correct": correct, "error": failed, "calls": len(trace),
            "ms": round(1000 * (perf_counter() - started)),
            "tool": {"selection": selected, "valid": looked_up is not None} if case.lookup else None,
            "input_tokens": None if failed else sum(step["input_tokens"] for step in trace),
            "output_tokens": None if failed else sum(step["output_tokens"] for step in trace), "steps": trace}


def campaign_summary(rows, conditions):
    groups = {name: [r for r in rows if r["condition"] == name] for name in conditions}
    for name, group in groups.items():
        yield {"type": "summary", "condition": name, **bench.summary(group),
               "vs_direct_single": bench.paired_results(group, groups["direct-single"]),
               "vs_hermes_single": bench.paired_results(group, groups["hermes-single"]),
               "families": {family: bench.summary([r for r in group if r["family"] == family])
                            for family in FAMILIES},
               "difficulty": {level: bench.summary([r for r in group if r["difficulty"] == level])
                              for level in DIFFICULTIES},
               "valid_tool_selections": sum(r["tool"]["valid"] for r in group if r["tool"] is not None)}


def pilot_selection(path):
    data = read_jsonl(path)
    run = next(row for row in data if row["type"] == "run")
    if run["split"] != "pilot":
        raise ValueError("Allocation selection requires a pilot trace")
    scores = {row["condition"]: row for row in data if row["type"] == "summary"}
    if len(scores) != 6 or any(row["errors"] or row["n"] != 15 for row in scores.values()):
        raise ValueError("The pilot has not completed all 90 trials without transport errors")
    chosen = {}
    for name in SWARMS:
        balanced, coordinator = (scores[f"{name}-{key}"]["correct"] for key in ALLOCATIONS)
        chosen[name] = "coordinator" if coordinator > balanced else "balanced"
    return run, chosen, sha256(path.read_bytes()).hexdigest()


def read_jsonl(path, *, allow_partial_last=False):
    rows = []
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                if allow_partial_last and not line.endswith("\n"):
                    break
                raise
    return rows


def corpus_digest(items):
    return sha256(json.dumps([vars(case) for case in items], sort_keys=True).encode()).hexdigest()


def run(args, emit, runtimes):
    cases = list(corpus(args.split))
    shares, pilot_digest = {}, None
    if args.split == "pilot":
        conditions = [*SINGLES, *(f"{name}-{share}" for name in SWARMS for share in ALLOCATIONS)]
    else:
        pilot, shares, pilot_digest = pilot_selection(args.pilot)
        if any(pilot[key] != getattr(args, key) for key in ("model", "budget", "temperature", "thinking", "seed")):
            raise ValueError("The holdout model, seed, budget and sampling must match the pilot")
        conditions = [*SINGLES, *(f"{name}-{shares[name]}" for name in SWARMS)]
    code = {file: sha256(Path(__file__).with_name(file).read_text(encoding="utf-8").encode()).hexdigest()
            for file in ("campaign.py", "benchmark.py")}
    if pilot_digest and pilot["code"] != code:
        raise ValueError("Pilot and holdout must use the same benchmark sources")
    trials = [(case, condition, rep) for rep in range(args.repeats) for case in cases for condition in conditions]
    random.Random(f"{args.seed}/{args.split}").shuffle(trials)
    header = {"type": "run", "split": args.split, "model": args.model, "seed": args.seed, "thinking": args.thinking,
              "budget": args.budget, "temperature": args.temperature, "repeats": args.repeats,
              "max_trials": args.max_trials, "max_requests": args.max_requests, "conditions": conditions,
              "cases": len(cases), "cases_sha256": corpus_digest(cases), "code": code,
              "pilot_trace_sha256": pilot_digest, "selected_allocations": shares}
    emit(header)
    previous = read_jsonl(args.resume) if args.resume else []
    if previous and next(row for row in previous if row["type"] == "run") != header:
        raise ValueError("Resume trace has different provenance or run settings")
    schedule = {(case.id, condition, rep) for case, condition, rep in trials}
    rows = [r for r in previous if r["type"] == "trial" and not r["error"]]
    done = {(r["case"], r["condition"], r["repetition"]) for r in rows}
    if len(rows) != len(done) or not done <= schedule:
        raise ValueError("Resume trace contains duplicate or unexpected trials")
    for row in rows:
        emit(row)
    for name, complete in runtimes.items():
        _, metrics = complete("Reply with FINAL: 1.", 128, args.seed)
        emit({"type": "warmup", "runtime": name, **metrics})
    with ThreadPoolExecutor(max_workers=args.max_requests) as requests:
        with ThreadPoolExecutor(max_workers=args.max_trials) as workers:
            futures = [workers.submit(run_trial, case, condition, rep, args, runtimes, requests)
                       for case, condition, rep in trials if (case.id, condition, rep) not in done]
            for task in as_completed(futures):
                row = task.result()
                emit(row)
                rows.append(row)
    if {(r["case"], r["condition"], r["repetition"]) for r in rows} != schedule:
        raise RuntimeError("The campaign did not produce the configured trial matrix")
    # Stable row order makes the paired bootstrap reproducible under concurrent execution.
    rows.sort(key=lambda r: (r["family"], r["case"], r["repetition"], r["condition"]))
    for row in campaign_summary(rows, conditions):
        emit(row)
    return int(any(row["error"] for row in rows))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--split", choices=("pilot", "holdout"), default="pilot")
    parser.add_argument("--pilot", type=Path)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--list-cases", action="store_true")
    parser.add_argument("--url", default=bench.URL)
    parser.add_argument("--model", default=bench.MODEL)
    parser.add_argument("--budget", type=int, default=2240)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--thinking", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--timeout", type=int, default=90)
    parser.add_argument("--max-trials", type=int, default=6)
    parser.add_argument("--max-requests", type=int, default=8)
    args = parser.parse_args(argv)
    args.url = args.url.rstrip("/")
    args.repeats = 1 if args.split == "pilot" else 2
    if min(args.max_trials, args.max_requests, args.timeout) < 1 or args.budget < 200:
        parser.error("Positive concurrency and timeout, and a budget of at least 200 tokens, are required")
    if args.split == "holdout" and not args.list_cases and args.pilot is None:
        parser.error("Holdout needs --pilot with the completed pilot trace")
    output = sys.stdout

    def emit(row):
        print(json.dumps(row, ensure_ascii=True), file=output, flush=True)

    if args.list_cases:
        for case in corpus(args.split):
            emit(vars(case))
        return 0
    qwen = bench.Qwen(args)
    advertised = bench.request_json(f"{args.url}/models", None, qwen.key, args.timeout)["data"]
    model = next((entry for entry in advertised if entry["id"] == args.model), None)
    if model is None:
        raise SystemExit(f"Configured model {args.model} was not advertised")
    emit({"type": "model", "id": model["id"], "root": model.get("root"), "max_model_len": model.get("max_model_len")})
    with redirect_stdout(sys.stderr), bench.hermes_runtime(qwen) as hermes:
        return run(args, emit, {"direct": qwen, "hermes": hermes})


if __name__ == "__main__":
    sys.exit(main())
