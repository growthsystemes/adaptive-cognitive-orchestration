#!/usr/bin/env python3
"""Reproduce paired Qwen Swarm experiments on public datasets."""

import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from dataclasses import asdict, dataclass, replace
from functools import partial
from hashlib import sha256
from importlib.metadata import version
import json
import math
from pathlib import Path
import random
import re
import sqlite3
from statistics import mean
from threading import BoundedSemaphore
from time import perf_counter
from urllib.parse import urlsplit

import benchmark as bench
from campaign import read_jsonl
import research_data as data
from research_environments import CraftingTrial, ResearchEnvironment, build_browse_index
from research_graph import GRAPH_CONTRACT, invocation_signature
from research_output import json_output, output_index
import research_quality as quality
from research_runtime import completions
from research_scores import (
    musique_prediction, musique_score, normalized_answer, plan_tokens, taskbench_prediction, taskbench_score,
)
from research_workbench import (DEFAULT_REVIEW_TOKENS, DEFAULT_TURN_TOKENS, FRAMINGS, TRUNCATION_RECOVERIES,
                                WorkbenchLimits, sandbox)
import routing
from topologies import Session

# Version 2 adds per-call reasoning text, timing, prompt digest, response identity and optional logprobs.
TRACE_SCHEMA = "aco-trace/2"
SAMPLING_OPTIONS = bench.SAMPLING_OPTIONS


ARMS = ("solo", "loop", "best-of-n", "vote", "swarm", "verifier", "dag", "blackboard", "adaptive",
        *sorted(set.union(*quality.QUALITY_ARMS.values())))
STATIC_MODEL_CONCURRENCY = 3
STATIC_ENSEMBLES = {"best-of-n", "vote", "swarm"}
RUNTIMES = {"direct": ("direct",), "hermes": ("hermes",), "both": ("direct", "hermes")}
SOURCE_FILES = ("research.py", "research_data.py", "research_scores.py", "research_workbench.py",
                "research_environments.py", "research_output.py", "research_runtime.py", "topologies.py",
                "benchmark.py", "campaign.py", "routing.py", "structural.py", "research_graph.py", "research_quality.py")
DEFAULTS = {
    "taskbench": ["solo", "best-of-n", "dag", "adaptive"],
    "musique-ans": ["solo", "loop", "best-of-n", "dag", "adaptive"],
    "musique-full": ["solo", "loop", "best-of-n", "dag", "adaptive"],
    **{dataset: ["solo", "loop", "dag", "blackboard", "adaptive"] for dataset in data.TOOL_DATASETS},
}


@dataclass(frozen=True)
class Prompt:
    family: str
    text: str
    request: str
    named_arguments: bool
    targets: tuple = ()
    positional_single_inputs: tuple = ()
    quality_contracts: bool = False
    tool_ids: tuple = ()
    paragraphs: tuple = ()
    paragraph_ids: frozenset | None = None

    def prompt(self, _targets):
        return self.text


class PublicSession(Session):
    REVIEW_ROLES = {
        "verification", "self-review", "generic-review", "specialist-review", "graph-repair",
        "write-verifier", "batch-verifier",
    }

    def __init__(self, task, complete, seed, review_complete=None):
        super().__init__(task, complete, seed)
        self.review_complete = review_complete

    def completion(self, role):
        return self.review_complete if self.review_complete is not None and role in self.REVIEW_ROLES else self.complete

    @staticmethod
    def parse_selection(text, tag):
        return output_index(json_output(text, tag))

    def solve(self, role, targets, cap, offset, extra=""):
        prompt = self.task.prompt(targets) + "\n" + extra
        if self.task.quality_contracts and self.task.family.startswith("musique-"):
            prompt += ('\nIn the final JSON, keep the exact standalone value in "answer". '
                       'Keep any supporting sentence in "explanation". Preserve required name or place qualifiers.')
        prompt += "\nEnd with FINAL: <JSON object>."
        text, _ = self.call(role, prompt, cap, offset)
        value = json_output(text, "FINAL")
        prediction = self.prediction(value)
        self.steps[-1]["valid_output"] = prediction is not None
        if role == "draft":
            self.candidates = [prediction]
        return prediction, text

    def prediction(self, value):
        task = self.task
        if task.family == "taskbench":
            return taskbench_prediction(value, task.named_arguments, task.positional_single_inputs,
                                        tool_ids=task.tool_ids, quality=task.quality_contracts)
        return musique_prediction(value, task.request, paragraph_ids=task.paragraph_ids,
                                  quality=task.quality_contracts)

    def parallel(self, specs, *, raw_calls=False):
        def branch(spec):
            child = PublicSession(self.task, self.complete, self.seed)
            operation = child.call if raw_calls else child.solve
            return operation(*spec), child.steps

        with ThreadPoolExecutor(len(specs)) as pool:
            results = list(pool.map(branch, specs))
        for _, steps in results:
            self.steps.extend(steps)
        return [result for result, _ in results]

    def vote_key(self, value):
        if self.task.family == "taskbench":
            if graph := value.get("invocation_graph"):
                nodes, edges = invocation_signature(graph)
                return ("invocation_graph", tuple(sorted(
                    json.dumps(node, sort_keys=True, ensure_ascii=False) for node in nodes)), tuple(edges))
            return tuple(frozenset(Counter(tokens).items()) for tokens in plan_tokens(value))
        return value["answerable"], tuple(normalized_answer(value["answer"]))

    def vote(self, candidates):
        ballots = {}
        counts = Counter()
        for value in candidates:
            if value is None:
                continue
            key = self.vote_key(value)
            ballots.setdefault(key, value)
            counts[key] += 1
        # Candidate order is fixed by seed and independent of branch completion time.
        return ballots[counts.most_common(1)[0][0]] if counts else None

    def execute(self, arm, budget):
        if arm == "shared-review":
            return quality.shared_review(self, budget)
        if arm == "shared-aggregation":
            return quality.shared_aggregation(self, budget)
        if arm == "graph-validator":
            return quality.graph_validator(self, budget)
        if arm == "adaptive-repair":
            return quality.adaptive_repair(self, budget, parse_plan)
        if arm in ("graph-swarm", "graph-sequential"):
            return quality.graph_construction(self, budget, sequential=arm == "graph-sequential")
        if arm == "evidence-first":
            return quality.evidence_first(self, budget, parse_plan)
        if arm == "evidence-filter":
            return quality.evidence_filter(self, budget)
        if arm in ("vote", "swarm"):
            # Use the same candidate prompts, seeds and caps as best-of-n.
            *caps, coordinator_cap = bench.budgets(budget, 4)
            results = self.parallel([("candidate", (), cap, i + 1, "") for i, cap in enumerate(caps)])
            self.candidates = [value for value, _ in results]
            voted = self.vote(self.candidates)
            if arm == "vote":
                return voted
            proposals = json.dumps([text for _, text in results], ensure_ascii=False)
            answer, _ = self.solve(
                "coordinator", (), coordinator_cap, 30,
                "Check these independent proposals against the request and its evidence. "
                "Synthesize a complete solution, correcting any errors.\nProposals:\n" + proposals,
            )
            return answer if answer is not None else voted
        if arm == "verifier":
            draft_cap, review_cap, revision_cap = bench.budgets(budget, 3)
            draft, text = self.solve("draft", (), draft_cap, 0)
            review, _ = self.call(
                "verification", self.task.text + "\nCheck the draft for concrete errors against the public request "
                "and evidence. End with REVIEW: {\"issues\": [\"specific issue\"]}. "
                "Use an empty list if no correction is needed.\nDraft:\n" + text,
                review_cap, 10,
            )
            value = json_output(review, "REVIEW")
            issues = value.get("issues") if isinstance(value, dict) else None
            usable = isinstance(issues, list) and all(isinstance(issue, str) and issue.strip() for issue in issues)
            self.steps[-1]["review_valid"] = usable
            if draft is not None and (not usable or not issues):
                return draft
            revised, _ = self.solve(
                "final", (), revision_cap, 20,
                "Correct the draft using the task and any valid concerns from the review.\nDraft:\n"
                + text + "\nReview issues:\n" + json.dumps(issues if usable else []),
            )
            return revised if revised is not None else draft
        return super().execute(arm, budget)

    def decompose(self, budget, shared=False, max_calls=None):
        text, _ = self.call(
            "planner", self.task.text +
            '\nDecompose the request into 1 to 4 small subproblems. '
            'End with PLAN: [{"task": "first subproblem", "depends_on": []}]. '
            'Dependencies are zero-based indices of earlier subproblems. Use [] for independent work.',
            budget // 3, 10)
        plan = parse_plan(text)
        if plan is None:
            self.plan_valid = False
            return "The planner supplied no usable decomposition."
        if max_calls is not None and len(self.steps) + len(plan) >= max_calls:
            self.plan_valid = False
            return "The remaining calls are reserved for the executing agent."
        self.plan_valid = True
        caps = bench.budgets(budget - budget // 3, len(plan))
        notes = {}
        while len(notes) < len(plan):
            ready = [i for i, unit in enumerate(plan) if i not in notes and set(unit["depends_on"]) <= notes.keys()]

            def investigate(i):
                unit = plan[i]
                context = notes if shared else {j: notes[j] for j in unit["depends_on"]}
                prompt = (f"{self.task.text}\nInvestigate this subproblem: {unit['task']}\n"
                          f"Earlier findings: {json.dumps(context)}\nReturn evidence and proposed next steps.")
                child = PublicSession(self.task, self.complete, self.seed)
                answer, _ = child.call("worker", prompt, caps[i], 20 + i)
                return answer, child.steps

            with ThreadPoolExecutor(len(ready)) as pool:
                results = list(pool.map(investigate, ready))
            for i, (answer, steps) in zip(ready, results):
                notes[i] = answer
                self.steps.extend(steps)
        return json.dumps([{"subproblem": unit["task"], "finding": notes[i]} for i, unit in enumerate(plan)])


def parse_plan(text):
    plan = json_output(text, "PLAN")
    if not isinstance(plan, list) or not 1 <= len(plan) <= 4:
        return None
    validated = []
    for index, unit in enumerate(plan):
        if (not isinstance(unit, dict) or not isinstance(unit.get("task"), str)
                or not unit["task"].strip() or not isinstance(unit.get("depends_on"), list)):
            return None
        dependencies = [output_index(parent) for parent in unit["depends_on"]]
        if any(parent is None or not 0 <= parent < index for parent in dependencies):
            return None
        validated.append(dict(task=unit["task"], depends_on=dependencies))
    return validated


def public_features(task):
    return [1, math.log2(1 + len(task.request.split())) / 10,
            math.log2(1 + len(task.text)) / 20,
            math.log2(1 + sum(task.request.count(mark) for mark in ("?", ",", ";"))) / 5]


def route(task, features, policy):
    if policy is None:
        return "dag" if len(task.request.split()) >= 30 else "solo"
    scale, penalty = policy["scale"], policy["penalty"]
    estimates = {arm: routing.predict(weights, features, scale) for arm, weights in policy["models"].items()}
    return max(estimates, key=lambda arm: estimates[arm][0] - penalty * estimates[arm][1] / scale)


def train_router(path, holdout, penalty):
    train, *trace = read_jsonl(path)
    for field in ("experiment", "dataset", "sample_seed", "model", "temperature",
                  "thinking", "seeds", "budget", "timeout", "sources", "code", "url", "environment", "runtimes",
                  "runtime_build", "workbench_max_calls", "workbench_review_tokens", "quality_contracts", "workbench_limits", "review_thinking", "workbench_read_reference_sha256"):
        if train.get(field) != holdout.get(field):
            raise ValueError(f"Router development provenance differs: {field}")
    if train["split"] != "dev" or set(train["group_ids"]) & set(holdout["group_ids"]):
        raise ValueError("The router requires a disjoint development trace")
    arms = [arm for arm in holdout["conditions"] if arm != "adaptive"]
    if "solo" not in arms or len(arms) < 2:
        raise ValueError("Router training requires solo and an alternative static arm")
    expected = {(case, seed, arm, runtime) for case in train["case_ids"]
                for seed in train["seeds"] for arm in arms for runtime in train["runtimes"]}
    rows = {}
    for row in trace:
        if row["type"] != "trial" or row["condition"] not in arms:
            continue
        key = (row["case"], row["seed"], row["condition"], row["runtime"])
        if key in rows or key not in expected or row["error"]:
            raise ValueError("Router training requires complete, error-free paired development trials")
        rows[key] = row
    if rows.keys() != expected:
        raise ValueError("Router development trace is missing paired trials")
    policies = {}
    for runtime in train["runtimes"]:
        current = [row for row in rows.values() if row["runtime"] == runtime]
        scale = mean(routing.cost(row) for row in current if row["condition"] == "solo") or 1
        models = {arm: list(routing.fit([row for row in current if row["condition"] == arm], scale,
                                        lambda row: row["routing_features"])) for arm in arms}
        policies[runtime] = dict(models=models, penalty=penalty, scale=scale)
    return dict(runtimes=policies, development_sha256=data.file_hash(path))


def case_prompt(case, dataset, quality_contracts=False):
    text = case.model_prompt()
    named = case.stratum.startswith("dailylifeapis/")
    paragraphs = tuple(case.setup.get("paragraphs", ())) if quality_contracts else ()
    if quality_contracts and dataset == "taskbench":
        arguments = ('Use named arguments as an object or an array of {"name","value"} objects.' if named else
                     'Use ordered argument arrays in catalog input order. Ask for no invented arguments.')
        text = f"{case.prompt}{case.context}{GRAPH_CONTRACT} {arguments}"
    elif quality_contracts and dataset.startswith("musique-"):
        text = f"{case.prompt}{case.context}{quality.MUSIQUE_CONTRACT}"
    return Prompt(dataset, text, case.prompt, named,
                  positional_single_inputs=case.setup.get("positional_single_inputs", ()),
                  quality_contracts=quality_contracts, tool_ids=case.setup.get("tool_ids", ()),
                  paragraphs=paragraphs, paragraph_ids=frozenset(p["id"] for p in paragraphs) if paragraphs else None)


def evaluate(case, dataset, arm, seed, budget, complete, work=None, policy=None, workbench_max_calls=None,
             quality_contracts=False, workbench_limits=None, review_complete=None):
    task = case_prompt(case, dataset, quality_contracts)
    session = PublicSession(task, complete, seed, review_complete)
    features = public_features(task)
    chosen = route(task, features, policy) if arm == "adaptive" else arm
    start = perf_counter()
    answer, error = None, None
    try:
        advice = ""
        remaining = budget
        if chosen in ("dag", "blackboard") and workbench_max_calls != 1:
            coordination = budget // 3 if work else budget // 2
            advice = session.decompose(coordination, shared=chosen == "blackboard", max_calls=workbench_max_calls)
            remaining -= coordination
        if isinstance(work, ResearchEnvironment):
            answer = work.run(session, remaining, case, review=(chosen == "loop"), advice=advice)
        elif work:
            guard = chosen if chosen in ("guardian", "transactional") else None
            control = {"guard": guard, "limits": workbench_limits} if guard or workbench_limits else {}
            if chosen in ("swarm", "vote"):
                control["ensemble"] = chosen
            answer = work.run(session, remaining, review=(chosen == "loop"), advice=advice,
                              verify_writes=chosen == "verifier" or guard is not None,
                              max_calls=workbench_max_calls, **control)
        elif chosen == "gold-evidence":
            answer = quality.evidence_filter(session, remaining, gold_ids=case.gold["support"])
        elif advice:
            answer, _ = session.solve("final", (), remaining, 100, "Check these prior findings:\n" + advice)
        else:
            answer = session.execute(chosen, remaining)
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        error = bench.error_label(exc)
    elapsed = round(1000 * (perf_counter() - start))
    error = error or next((step["error"] for step in session.steps if "error" in step), None)
    candidates = None
    if work:
        try:
            target = case if isinstance(work, ResearchEnvironment) else case.gold
            correct, metrics = work.score(answer, target)
        except (OSError, RuntimeError, ValueError, KeyError, TypeError, IndexError) as exc:
            error = error or bench.error_label(exc)
            correct, metrics = False, {}
    else:
        scorer = (taskbench_score if dataset == "taskbench"
                  else partial(musique_score, format_diagnostics=quality_contracts))
        correct, metrics = scorer(answer, case.gold)
        if hasattr(session, "candidates"):
            candidates = []
            for value in session.candidates:
                valid, scores = scorer(value, case.gold)
                candidates.append(dict(answer=value, correct=valid, metrics=scores))
            if not error:
                any_correct = any(candidate["correct"] for candidate in candidates)
                metrics.update(candidate_oracle=float(any_correct),
                               candidate_loss=float(any_correct and not correct),
                               candidate_gain=float(correct and not any_correct))
    alternatives = {}
    if hasattr(session, "alternatives"):
        for name, (value, indices) in session.alternatives.items():
            steps = [session.steps[index] for index in indices]
            failed = any("error" in step for step in steps)
            exact, scores = scorer(value, case.gold)
            alternatives[name] = dict(answer=value, correct=bool(exact and not failed), metrics=scores,
                                      step_indices=indices, error=failed,
                                      input_tokens=sum(step.get("input_tokens", 0) for step in steps),
                                      output_tokens=sum(step.get("output_tokens", 0) for step in steps))
        if chosen == "shared-aggregation":
            alternatives["oracle_diagnostic"] = dict(
                correct=any(item["correct"] for item in candidates or ()), metrics={}, error=False,
                step_indices=tuple(range(3)))
    result = dict(type="trial", case=case.id, group=group_id(case), family=case.stratum, annotations=case.features,
                seed=seed, repetition=seed, condition=arm, selected=chosen, answer=answer, routing_features=features,
                answerable=case.gold.get("answerable"), correct=bool(correct and not error), metrics=metrics,
                plan_valid=getattr(session, "plan_valid", None), error=bool(error), error_detail=error,
                ms=elapsed, steps=session.steps, candidates=candidates,
                input_tokens=sum(step["input_tokens"] for step in session.steps) if not error else None,
                output_tokens=sum(step["output_tokens"] for step in session.steps) if not error else None)
    if quality_contracts:
        cached = [step["cached_input_tokens"] for step in session.steps if step.get("cached_input_tokens") is not None]
        result["cached_input_tokens"] = sum(cached) if cached else None
        result["cache_reported_calls"] = len(cached)
    if alternatives:
        result["alternatives"] = alternatives
    return result


def group_id(case):
    return sha256(case.group.encode()).hexdigest()


def paired_metric_deltas(rows, reference):
    baseline = {(row["case"], row["seed"]): row["metrics"] for row in reference if not row["error"]}
    deltas = defaultdict(list)
    for row in rows:
        key = row["case"], row["seed"]
        if row["error"] or key not in baseline:
            continue
        scores = baseline[key]
        for metric in sorted(row["metrics"].keys() & scores.keys()):
            deltas[metric].append(row["metrics"][metric] - scores[metric])
    return {metric: dict(pairs=len(values), delta=mean(values)) for metric, values in deltas.items()}


def summaries(rows, dataset, arms, runtime="direct", direct=(), reference_arm=None):
    buckets = defaultdict(list)
    for row in rows:
        buckets[None, None].append(row)
        buckets["stratum", row["family"]].append(row)
        for key in ("shape", "depth", "width", "density", "domains", "reference_actions", "recipe"):
            if key in row["annotations"]:
                value = row["annotations"][key]
                if key == "density":
                    value = "0" if value == 0 else "(0,0.5]" if value <= 0.5 else "(0.5,1]"
                buckets[key, value].append(row)
    for arm in arms:
        for (dimension, value), bucket in buckets.items():
            selected = [r for r in bucket if r["condition"] == arm]
            reference = [r for r in bucket if r["condition"] == "solo"]
            fixed_reference = [r for r in bucket if r["condition"] == reference_arm]
            metrics, pairs = defaultdict(list), defaultdict(list)
            for row in selected:
                for key, value in row["metrics"].items():
                    metrics[key].append(value)
                if dataset == "musique-full":
                    pairs[row["group"], row["seed"]].append(row)
            for pair in pairs.values():
                if len(pair) != 2:
                    continue
                ans = next(r for r in pair if r["answerable"])
                sufficient = all(r["metrics"]["sufficiency"] and not r["error"] for r in pair)
                for key in ("answer_f1", "support_f1"):
                    metrics[f"group_{key}"].append(ans["metrics"][key] if sufficient else 0)
            direct_reference = [r for r in direct if r["condition"] == arm
                                and (dimension is None or r["family"] == value)] if dimension in (None, "stratum") else []
            vs_solo = (bench.paired_results(selected, reference, cluster="group")
                       if arm != "solo" and dimension in (None, "stratum") else None)
            vs_reference = None
            if fixed_reference and arm != reference_arm and dimension in (None, "stratum"):
                vs_reference = (vs_solo if reference_arm == "solo" else
                                bench.paired_results(selected, fixed_reference, cluster="group"))
            yield dict(type="summary", runtime=runtime, condition=arm, dimension=dimension, value=value,
                       **bench.summary(selected),
                       metrics={key: mean(values) for key, values in metrics.items()},
                       selected=dict(Counter(r["selected"] for r in selected)),
                       vs_solo=vs_solo, vs_reference=vs_reference,
                       metric_deltas_vs_reference=paired_metric_deltas(selected, fixed_reference)
                       if vs_reference else None,
                       vs_direct=bench.paired_results(selected, direct_reference, cluster="group"))


def paired_oracle(rows, arms, runtime, reference_arm):
    fixed = [arm for arm in arms if arm != "adaptive"]
    if len(fixed) < 2:
        return None
    by_arm = {arm: [row for row in rows if row["condition"] == arm] for arm in fixed}
    wins = {arm: sum(row["correct"] for row in trials) for arm, trials in by_arm.items()}
    best = max(fixed, key=wins.get)
    successful = {(row["case"], row["seed"]) for trials in by_arm.values() for row in trials if row["correct"]}
    reference = by_arm[reference_arm or best]
    oracle = [dict(row, correct=(row["case"], row["seed"]) in successful) for row in reference]
    return dict(type="oracle", runtime=runtime, conditions=fixed, n=len(oracle), correct=len(successful),
                best_observed_arm=best, best_observed_correct=wins[best], reference_arm=reference_arm,
                headroom_pp=round(100 * (len(successful) - wins[best]) / len(oracle), 2),
                vs_reference=bench.paired_results(oracle, reference, cluster="group") if reference_arm else None)



def ablation_summaries(trials, condition, runtime):
    baseline_name = "draft" if condition == "shared-review" else "vote"
    reference = []
    alternatives = defaultdict(list)
    for row in trials:
        for name, values in row.get("alternatives", {}).items():
            record = dict(row)
            record.update(values)
            alternatives[name].append(record)
            if name == baseline_name:
                reference.append(record)
    by_key = {(row["case"], row["seed"]): row for row in reference}
    for name, records in alternatives.items():
        paired = [row for row in records if (row["case"], row["seed"]) in by_key]
        yield {
            "type": "ablation_summary", "condition": condition, "alternative": name, "runtime": runtime,
            "reference": baseline_name, "correct": sum(row["correct"] for row in records),
            "n": len(records), "planned_trials": len(trials),
            "errors": sum(row.get("error", False) for row in records),
            "physical_calls_suite": sum(len(row["steps"]) for row in trials),
            "logical_calls": sum(len(row["step_indices"]) for row in records),
            "logical_input_tokens": sum(sum(row["steps"][i].get("input_tokens", 0) for i in row["step_indices"])
                                        for row in records),
            "logical_output_tokens": sum(sum(row["steps"][i].get("output_tokens", 0) for i in row["step_indices"])
                                         for row in records),
            "paired": bench.paired_results(paired, reference, cluster="group") if paired else None,
            "metric_deltas": paired_metric_deltas(paired, reference),
        }

def run(args, cases, header, work, runners):
    indexed = {case.id: case for case in cases}
    schedule = [(case.id, arm, seed, runner) for case in cases for arm in args.arms
                for seed in args.seeds for runner in header["runtimes"]]
    random.Random(args.sample_seed).shuffle(schedule)
    if args.shard:
        # Every shard shuffles the same schedule and keeps every N-th trial: the shards partition it.
        index, count = args.shard
        schedule = schedule[index::count]
    valid, prior = set(schedule), {}
    if args.resume:
        previous = read_jsonl(args.resume, allow_partial_last=True)
        if not previous or previous[0] != header:
            raise ValueError("Resume requires an identical run header")
        for row in previous[1:]:
            if row["type"] != "trial":
                continue
            key = row["case"], row["condition"], row["seed"], row["runtime"]
            if key not in valid or key in prior:
                raise ValueError("Unexpected or duplicate prior trial")
            prior[key] = row

    rows = defaultdict(list)
    policies = header["policy"]["runtimes"] if header["policy"] else {}
    review_complete = (bench.Qwen(argparse.Namespace(**(vars(args) | {"thinking": args.review_thinking == "on"})))
                       if args.review_thinking else None)
    if args.trial_workers > 1:
        slots = BoundedSemaphore(STATIC_MODEL_CONCURRENCY)

        def limited(complete):
            def call(prompt, cap, seed):
                with slots:
                    return complete(prompt, cap, seed)
            return call

        runners = {name: limited(complete) for name, complete in runners.items()}
        if review_complete is not None:
            review_complete = limited(review_complete)

    def evaluate_trial(key):
        case_id, arm, seed, runner = key
        row = prior.get(key)
        if row is None or row["error"]:
            row = evaluate(indexed[case_id], args.dataset, arm, seed, args.budget,
                           runners[runner], work, policies.get(runner), args.workbench_max_calls,
                           args.quality_contracts, args.workbench_limits, review_complete)
            row["runtime"] = runner
        return row

    executor = ThreadPoolExecutor(args.trial_workers) if args.trial_workers > 1 else nullcontext()
    with args.out.open("x", encoding="utf-8", newline="\n") as out, executor as pool:
        def emit(row):
            print(json.dumps(row, ensure_ascii=True), file=out, flush=True)

        emit(header)
        trials_in_order = (pool.map(evaluate_trial, schedule) if pool else map(evaluate_trial, schedule))
        for row in trials_in_order:
            rows[row["runtime"]].append(row)
            emit(row)
        if not args.shard:
            emit_summaries(emit, rows, args.dataset, args.arms, args.reference_arm)
    return int(any(row["error"] for trials in rows.values() for row in trials))


def emit_summaries(emit, rows, dataset, arms, reference_arm):
    for runner, trials in rows.items():
        direct = rows.get("direct", ()) if runner == "hermes" else ()
        for row in summaries(trials, dataset, arms, runner, direct, reference_arm):
            emit(row)
        for condition in ("shared-review", "shared-aggregation"):
            paired = [row for row in trials if row["condition"] == condition]
            if paired:
                for alt in ablation_summaries(paired, condition, runner):
                    emit(alt)
        oracle = paired_oracle(trials, arms, runner, reference_arm)
        if oracle:
            emit(oracle)


def merge_shards(paths, out):
    """Join shard traces of one run into a single trace with the summaries of an unsharded run."""
    headers, trials = [], []
    for path in paths:
        rows = read_jsonl(Path(path))
        headers.append(rows[0])
        trials += [row for row in rows[1:] if row["type"] == "trial"]
    counts = {header["shard"].split("/")[1] if header.get("shard") else None for header in headers}
    if len(counts) != 1 or None in counts:
        raise ValueError("Merge requires shard traces of one sharding")
    count = int(counts.pop())
    if sorted(int(h["shard"].split("/")[0]) for h in headers) != list(range(count)):
        raise ValueError(f"Merge requires each of the {count} shards exactly once")
    shared = [{k: v for k, v in h.items() if k != "shard"} for h in headers]
    if any(h != shared[0] for h in shared[1:]):
        raise ValueError("Shard headers differ beyond the shard index")
    header = shared[0] | {"shard": None, "merged_shards": count}
    keys = [(row["case"], row["condition"], row["seed"], row["runtime"]) for row in trials]
    expected = {(case, arm, seed, runner) for case in header["case_ids"] for arm in header["conditions"]
                for seed in header["seeds"] for runner in header["runtimes"]}
    if len(keys) != len(set(keys)) or set(keys) != expected:
        raise ValueError(f"Shards hold {len(set(keys))} distinct trials for {len(expected)} planned "
                         f"({len(keys) - len(set(keys))} duplicates)")
    order = {case: i for i, case in enumerate(header["case_ids"])}
    trials.sort(key=lambda row: (order[row["case"]], header["conditions"].index(row["condition"]), row["seed"],
                                 row["runtime"]))
    rows = defaultdict(list)
    with Path(out).open("x", encoding="utf-8", newline="\n") as handle:
        def emit(row):
            print(json.dumps(row, ensure_ascii=True), file=handle, flush=True)

        emit(header)
        for row in trials:
            rows[row["runtime"]].append(row)
            emit(row)
        emit_summaries(emit, rows, header["dataset"], header["conditions"], header["reference_arm"])
    return len(trials)


def arguments(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=data.DATASETS)
    parser.add_argument("--cache", type=Path, default=Path.home() / ".cache" / "qwen-swarm")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--fetch", action="store_true")
    mode.add_argument("--plan", action="store_true")
    mode.add_argument("--verify", action="store_true", help="Run the scorers on reference answers without a model")
    mode.add_argument("--out", type=Path)
    parser.add_argument("--quality-contracts", action="store_true", help="Use explicit invocation IDs and typed evidence")
    parser.add_argument("--tasks-only", action="store_true", help="Download BrowseComp-Plus questions without the corpus")
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--router-dev", type=Path, help="Paired development trace used to fit the adaptive router")
    parser.add_argument("--router-penalty", type=float, default=0.05)
    parser.add_argument("--split", choices=("all", "dev", "holdout"), default="holdout")
    parser.add_argument("--limit", type=int, help="Maximum number of groups before the trial matrix")
    parser.add_argument("--exclude-trace", type=Path, action="append", default=[],
                        help="Exclude all case groups in an earlier trace manifest")
    parser.add_argument("--exclude-trace-cases", type=Path, action="append", default=[],
                        help="For development, exclude individual cases within existing templates")
    parser.add_argument("--workbench-read-references", type=Path,
                        help="JSONL of prewritten exact-answer aliases for selected read-only cases")
    parser.add_argument("--case-limit", type=int, help="Maximum number of individual TaskBench, MuSiQue-Ans or WorkBench cases")
    parser.add_argument("--workbench-max-calls", type=int, help="Maximum model calls per WorkBench trial")
    parser.add_argument("--workbench-max-agent-turns", type=int, help="WorkBench actor turns including closure")
    parser.add_argument("--workbench-max-verification-calls", type=int, help="WorkBench review calls per trial")
    parser.add_argument("--workbench-review-context", choices=("full", "focused"))
    parser.add_argument("--workbench-turn-tokens", type=int,
                        help=f"Generation cap per agent turn, thinking included (default: {DEFAULT_TURN_TOKENS})")
    parser.add_argument("--workbench-truncation-recovery", choices=TRUNCATION_RECOVERIES,
                        help="After a truncated, unusable agent reply: reformat it (default) or resample the turn")
    parser.add_argument("--workbench-max-resamples", type=int, help="Resamples per agent turn (default: 2)")
    parser.add_argument("--workbench-framing", choices=tuple(FRAMINGS),
                        help="First line of the task instructions: synthetic (December wording, default) or neutral")
    parser.add_argument("--workbench-review-tokens", type=int,
                        help=f"Generation cap per write review (WorkBench default: {DEFAULT_REVIEW_TOKENS})")
    parser.add_argument("--trial-workers", type=int, default=1,
                        help="Parallel trials on static datasets with direct Qwen")
    parser.add_argument("--sample-seed", type=int, default=42)
    parser.add_argument("--arms", nargs="+", choices=ARMS)
    parser.add_argument("--reference-arm", choices=ARMS, help="Fixed arm chosen on development for paired comparisons")
    parser.add_argument("--seeds", nargs="+", type=int, default=[42, 1051])
    parser.add_argument("--budget", type=int, default=8960)
    parser.add_argument("--url")
    parser.add_argument("--model", default=bench.MODEL)
    parser.add_argument("--judge-url")
    parser.add_argument("--judge-model")
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--thinking", action="store_true")
    parser.add_argument("--logprobs", type=int, default=0,
                        help="Record a summary of answer-token logprobs with this many alternatives (0: off)")
    parser.add_argument("--review-thinking", choices=("on", "off"),
                        help="Override the thinking mode for direct Qwen review roles")
    parser.add_argument("--runtime", choices=RUNTIMES, default="direct")
    parser.add_argument("--shard", help="Run only shard I of N of the shuffled trial schedule, as I/N")
    for name, kind in SAMPLING_OPTIONS.items():
        parser.add_argument("--" + name.replace("_", "-"), type=kind,
                            help=f"Send {name} with every request (default: the server's own default)")
    args = parser.parse_args(argv)
    args.arms = args.arms or DEFAULTS[args.dataset]
    if (args.budget < 200 or args.timeout < 1 or not math.isfinite(args.temperature)
            or not 0 <= args.temperature <= 2 or (args.limit is not None and args.limit < 1)
            or len(set(args.arms)) != len(args.arms) or len(set(args.seeds)) != len(args.seeds)
            or not math.isfinite(args.router_penalty) or args.router_penalty < 0):
        parser.error("Use positive limits/timeouts, budget >= 200, temperature in [0,2], distinct arms and seeds")
    if args.shard is not None:
        match = re.fullmatch(r"([0-9]+)/([0-9]+)", args.shard)
        if not match or not 0 <= int(match[1]) < int(match[2]) <= 256 or not args.out:
            parser.error("--shard takes I/N with 0 <= I < N <= 256, and requires --out")
        args.shard = int(match[1]), int(match[2])
    if not 0 <= args.logprobs <= 20:
        parser.error("--logprobs must be between 0 and 20")
    args.workbench_limits = None
    separate_limits = (args.workbench_max_agent_turns, args.workbench_max_verification_calls,
                       args.workbench_review_context, args.workbench_turn_tokens,
                       args.workbench_truncation_recovery, args.workbench_max_resamples, args.workbench_framing)
    if any(value is not None for value in separate_limits):
        if args.dataset != "workbench":
            parser.error("WorkBench limits and review context require WorkBench")
        if args.workbench_max_agent_turns is not None and not 1 <= args.workbench_max_agent_turns <= 60:
            parser.error("WorkBench actor limit must be between 1 and 60")
        if args.workbench_max_verification_calls is not None and args.workbench_max_verification_calls < 0:
            parser.error("WorkBench review limit cannot be negative")
        if args.workbench_turn_tokens is not None and args.workbench_turn_tokens < 64:
            parser.error("WorkBench turn cap must be at least 64 tokens")
        if args.workbench_max_resamples is not None and not 0 <= args.workbench_max_resamples <= 5:
            parser.error("WorkBench resamples must be between 0 and 5")
        args.workbench_limits = WorkbenchLimits(
            args.workbench_max_agent_turns, args.workbench_max_verification_calls,
            args.workbench_review_context or "full", args.workbench_turn_tokens or DEFAULT_TURN_TOKENS,
            args.workbench_truncation_recovery or "reformat",
            2 if args.workbench_max_resamples is None else args.workbench_max_resamples,
            args.workbench_framing or "synthetic")
    experimental = set(args.arms) & set.union(*quality.QUALITY_ARMS.values())
    if args.trial_workers < 1:
        parser.error("--trial-workers must be positive")
    if args.trial_workers > 1 and (args.dataset in data.TOOL_DATASETS or args.runtime != "direct"):
        parser.error("Parallel trials require a static dataset and direct Qwen through --url")
    if args.review_thinking and (args.runtime != "direct"):
        parser.error("Role-specific thinking requires direct Qwen through --url")
    if experimental and (not args.quality_contracts or not experimental <= quality.QUALITY_ARMS.get(args.dataset, set())):
        parser.error("Quality architectures require --quality-contracts and a compatible dataset")
    if "gold-evidence" in args.arms and (args.split != "dev" or args.arms != ["gold-evidence"]
                                        or args.reference_arm or args.router_dev):
        parser.error("Gold evidence is a separate development-only diagnostic")
    unsupported = {"best-of-n"} if args.dataset == "workbench" else STATIC_ENSEMBLES
    if args.dataset in data.TOOL_DATASETS and unsupported.intersection(args.arms):
        parser.error("Unsupported ensemble for this tool environment")
    if args.case_limit is not None and (args.dataset not in ("taskbench", "musique-ans", "workbench") or args.case_limit < 1):
        parser.error("--case-limit requires TaskBench, MuSiQue-Ans or WorkBench and a positive value")
    for option, value in (("--workbench-max-calls", args.workbench_max_calls),
                          ("--workbench-review-tokens", args.workbench_review_tokens)):
        if value is not None and (args.dataset != "workbench" or value < 1):
            parser.error(f"{option} requires WorkBench and a positive value")
    if args.exclude_trace_cases and args.split != "dev":
        parser.error("Individual case exclusions are only for development")
    if args.workbench_read_references and args.dataset != "workbench":
        parser.error("Read-only references require WorkBench")
    if args.dataset == "workbench" and args.workbench_review_tokens is None:
        args.workbench_review_tokens = DEFAULT_REVIEW_TOKENS
    if "verifier" in args.arms and args.dataset in data.TOOL_DATASETS and args.dataset != "workbench":
        parser.error("Pre-write verification is available for WorkBench")
    if args.reference_arm and (args.reference_arm == "adaptive" or args.reference_arm not in args.arms):
        parser.error("--reference-arm requires a fixed arm included in --arms")
    if args.tasks_only and (not args.fetch or args.dataset != "browsecomp-plus"):
        parser.error("--tasks-only applies to --fetch browsecomp-plus")
    if args.resume and not args.out:
        parser.error("--resume requires --out")
    if args.router_dev and (not args.out or args.split != "holdout" or "adaptive" not in args.arms):
        parser.error("--router-dev requires a holdout run with the adaptive arm")
    if args.out:
        for field in ("url", "judge_url"):
            value = getattr(args, field)
            if value:
                url = value.rstrip("/")
                endpoint = urlsplit(url)
                if (endpoint.scheme not in ("http", "https") or not endpoint.hostname or endpoint.username is not None
                        or endpoint.query or endpoint.fragment):
                    parser.error(f"--{field.replace('_', '-')} must be an HTTP(S) endpoint without credentials")
                setattr(args, field, url)
        if not args.url:
            parser.error("--out requires an OpenAI-compatible Qwen endpoint via --url")
        if args.dataset in ("browsecomp-plus", "finance-agent") and not (args.judge_url and args.judge_model):
            parser.error("BrowseComp-Plus and Finance Agent require --judge-url and --judge-model")
        args.out = args.out.resolve()
        if args.out.exists():
            parser.error("Choose a new --out path")
    if args.resume:
        args.resume = args.resume.resolve()
    if args.router_dev:
        args.router_dev = args.router_dev.resolve()
    return args


def verify(cases, dataset, work):
    crafting_engine = None
    for case in cases:
        if work:
            ok, metrics = work.score({"final": "Verified", **case.gold}, case.gold)
            ok = ok and not metrics["side_effects"]
        elif dataset == "taskbench":
            predicted = taskbench_prediction(case.gold, case.stratum.startswith("dailylifeapis/"))
            ok, _ = taskbench_score(predicted, case.gold)
        elif dataset == "plancraft":
            trial = CraftingTrial(case, crafting_engine)
            crafting_engine = trial.engine
            ok = trial.target and trial.engine.step()["inventory"]
        elif dataset in ("browsecomp-plus", "finance-agent"):
            ok = bool(case.prompt.strip() and (case.gold["answer"].strip() or case.gold.get("rubric")))
        else:
            gold = case.gold
            prediction = dict(answerable=gold["answerable"], answer=gold["answers"][0] if gold["answerable"] else "",
                              support=gold["support"] if gold["answerable"] else [])
            ok, _ = musique_score(musique_prediction(prediction), gold)
        if not ok:
            raise ValueError(f"Reference rejected for {case.id}")



def selection_exclusions(paths, dataset, sources, field):
    excluded = set()
    for path in paths:
        with path.open(encoding="utf-8") as file:
            header = json.loads(file.readline())
        if header.get("dataset") != dataset or header.get("sources") != sources:
            raise ValueError(f"{path}: exclusion manifest uses a different dataset revision")
        excluded.update(header[field])
    return sorted(excluded)


def attach_read_references(cases, path):
    if path is None:
        return cases, None
    references = {}
    payload = path.read_bytes()
    for line in payload.decode("utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        if (row["case"] in references or not isinstance(row.get("answers"), list) or not row["answers"]
                or not all(isinstance(answer, str) and answer.strip() for answer in row["answers"])):
            raise ValueError("Read-only references require unique case IDs and nonempty answer aliases")
        references[row["case"]] = row["answers"]
    if not references or not references.keys() <= {case.id for case in cases}:
        raise ValueError("Read-only references must name selected WorkBench cases")
    return [replace(case, gold=dict(case.gold, read_answers=references[case.id])) if case.id in references else case
            for case in cases], sha256(payload).hexdigest()

def main(argv=None):
    args = arguments(argv)
    if args.fetch:
        print(data.fetch(args.cache, args.dataset, args.tasks_only))
        return 0
    tasks_only = args.dataset == "browsecomp-plus" and not args.out
    sources = data.fingerprint(args.cache, args.dataset, tasks_only=tasks_only)
    groups = selection_exclusions(args.exclude_trace, args.dataset, sources, "group_ids")
    case_ids = selection_exclusions(args.exclude_trace_cases, args.dataset, sources, "case_ids")
    cases = data.load(args.cache, args.dataset, args.split, args.limit, args.sample_seed,
                      case_limit=args.case_limit, excluded_group_ids=groups, excluded_case_ids=case_ids)
    cases, read_ref_hash = attach_read_references(cases, args.workbench_read_references)
    digest = sha256()
    for case in cases:
        digest.update(json.dumps(asdict(case), sort_keys=True).encode() + b"\n")
    header = dict(type="run", experiment="qwen-swarm-public-v2", trace_schema=TRACE_SCHEMA, dataset=args.dataset,
                  split=args.split, sample_seed=args.sample_seed, model=args.model, url=args.url,
                  temperature=args.temperature, thinking=args.thinking, logprobs=args.logprobs, timeout=args.timeout,
                  sampling={name: getattr(args, name) for name in SAMPLING_OPTIONS
                            if getattr(args, name) is not None} or None,
                  shard="/".join(map(str, args.shard)) if args.shard else None,
                  seeds=args.seeds, conditions=args.arms, reference_arm=args.reference_arm,
                  quality_contracts=args.quality_contracts, review_thinking=args.review_thinking,
                  trial_workers=args.trial_workers,
                  max_inflight_model_calls=STATIC_MODEL_CONCURRENCY if args.trial_workers > 1 else None,
                  runtimes=list(RUNTIMES[args.runtime]), budget=args.budget,
                  cases=len(cases), case_limit=args.case_limit, workbench_max_calls=args.workbench_max_calls,
                  workbench_review_tokens=args.workbench_review_tokens,
                  workbench_limits=asdict(args.workbench_limits) if args.workbench_limits else None,
                  groups=len({case.group for case in cases}), strata=dict(Counter(case.stratum for case in cases)),
                  trials=len(cases) * len(args.seeds) * len(args.arms) * len(RUNTIMES[args.runtime]),
                  case_ids=[case.id for case in cases], group_ids=sorted({group_id(case) for case in cases}),
                  excluded_group_ids=groups, excluded_case_ids=case_ids, workbench_read_reference_sha256=read_ref_hash,
                  sources=sources, selection_sha256=digest.hexdigest(), policy=None, environment=None,
                  code={name: sha256(Path(__file__).with_name(name).read_text(encoding="utf-8").encode()).hexdigest()
                        for name in SOURCE_FILES})
    if args.plan:
        print(json.dumps(header))
        return 0
    environment = (sandbox(data.dataset_dir(args.cache, args.dataset), args.workbench_review_tokens)
                   if args.dataset == "workbench" else nullcontext())
    with environment as work:
        if work:
            header["environment"] = {name: version(name) for name in ("numpy", "pandas")}
        if args.verify:
            verify(cases, args.dataset, work)
            print(json.dumps(dict(dataset=args.dataset, verified=len(cases), strata=header["strata"])))
            return 0
        if args.dataset == "plancraft":
            header["environment"] = {name: version(name) for name in ("plancraft", "numpy", "pillow")}
            work = ResearchEnvironment(args.dataset, args)
        elif args.dataset == "browsecomp-plus":
            root = data.dataset_dir(args.cache, args.dataset)
            index = build_browse_index(root, sources)
            header["environment"] = dict(index="sqlite-fts5-bm25-v1", sqlite=sqlite3.sqlite_version,
                                         judge_url=args.judge_url, judge_model=args.judge_model)
            work = ResearchEnvironment(args.dataset, args, index)
        elif args.dataset == "finance-agent":
            header["environment"] = dict(search="tavily-basic", judge_url=args.judge_url, judge_model=args.judge_model)
            work = ResearchEnvironment(args.dataset, args)
        with completions(args, header["runtimes"]) as (runners, runtime_build):
            header["runtime_build"] = runtime_build
            if args.router_dev:
                header["policy"] = train_router(args.router_dev, header, args.router_penalty)
            return run(args, cases, header, work, runners)


if __name__ == "__main__":
    raise SystemExit(main())
