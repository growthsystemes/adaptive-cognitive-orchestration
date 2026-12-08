"""Public-only construction, repair, and shared-input ablations."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
import re

from benchmark import budgets
from research_graph import GRAPH_CONTRACT, graph_issues, patch_graph
from research_output import json_output, output_index

MUSIQUE_CONTRACT = (
    'Return exactly one JSON object with "answerable", "answer" and "supporting_paragraph_ids". '
    'The answer is the standalone name, date, place, value or short phrase requested by the question. '
    'Keep identity qualifiers when they are part of the name, such as "Paris (Texas)". '
    'Write only "1839" for a requested year. Put any separate explanation or justification in '
    'an optional "explanation" field. Do not append a supporting sentence, reason, or passage citation to "answer". '
    'Use only actual paragraph IDs in supporting_paragraph_ids. '
    'If the passages do not suffice, return {"answerable":false,"answer":"","supporting_paragraph_ids":[]}.'
)
PATCH_CONTRACT = (
    'Return FINAL: {"patch":[...]}. For edges use add at /edges/- or remove or replace at /edges/<index>. '
    'Replace arguments at /nodes/<invocation_id>/arguments. Keep invocation IDs, tools and steps intact.'
)
SPECIALIST_REVIEW = {
    "taskbench": "Audit argument names and values, output references and their corresponding directed edges.",
    "musique-ans": "Audit entity identity, each answer-bearing passage and whether the passages entail the exact answer.",
    "musique-full": "Audit entity identity, entailment and whether an indispensable step lacks support.",
}
QUALITY_ARMS = {
    "workbench": {"guardian", "transactional"},
    "taskbench": {"adaptive-repair", "graph-validator", "shared-review", "shared-aggregation", "graph-swarm", "graph-sequential"},
    "musique-ans": {"adaptive-repair", "shared-review", "shared-aggregation", "evidence-first", "evidence-filter", "gold-evidence"},
    "musique-full": {"adaptive-repair", "shared-review", "shared-aggregation", "evidence-first", "evidence-filter", "gold-evidence"},
}


def encode(value):
    return json.dumps(value, ensure_ascii=False)


def apply_graph_repair(session, graph, cap, offset, instructions, issues):
    text, _ = session.call(
        "graph-repair",
        f"{session.task.text}\n{instructions}\n{PATCH_CONTRACT}\n"
        f"Plan:\n{encode(graph)}\nIssues:\n{encode(issues)}",
        cap, offset,
    )
    reply = json_output(text, "FINAL")
    updated = patch_graph(graph, reply.get("patch")) if isinstance(reply, dict) else None
    if updated is not None and not graph_issues(updated, session.task.tool_ids):
        prediction = session.prediction(updated)
        if prediction is not None:
            session.steps[-1]["applied_patch"] = reply["patch"]
            return prediction
    return None


def shared_review(session, budget):
    draft_cap, review_cap, repair_cap = budgets(budget, 3)
    draft, raw = session.solve("draft", (), draft_cap, 0)
    prefix = tuple(range(len(session.steps)))
    session.alternatives = {"draft": (draft, prefix)}
    styles = {
        "self": "Review your own draft for concrete mistakes.",
        "generic": "Act as an independent reviewer. Identify concrete mistakes in the draft.",
        "specialist": SPECIALIST_REVIEW[session.task.family],
    }
    for style, instruction in styles.items():
        start = len(session.steps)
        text, _ = session.call(
            f"{style}-review",
            f"{session.task.text}\n{instruction}\nEnd with REVIEW: "
            '{"issues":["specific correction"]}. Return an empty list if no correction is needed.'
            f"\nShared draft:\n{raw}",
            review_cap, 10,
        )
        review = json_output(text, "REVIEW")
        issues = review.get("issues") if isinstance(review, dict) else None
        usable = isinstance(issues, list) and all(isinstance(issue, str) and issue.strip() for issue in issues)
        session.steps[-1]["review_valid"] = usable
        revised = None
        if usable and (issues or draft is None):
            graph = draft.get("invocation_graph") if draft is not None else None
            if graph is not None:
                revised = apply_graph_repair(session, graph, repair_cap, 20, "Fix the reviewed issues.", issues)
            else:
                revised, _ = session.solve("repair", (), repair_cap, 20,
                                           f"Correct this draft using the issues.\n{raw}\n{encode(issues)}")
        session.alternatives[style] = (revised if revised is not None else draft,
                                       (*prefix, *range(start, len(session.steps))))
    return session.alternatives["generic"][0]


def shared_aggregation(session, budget):
    *caps, cap = budgets(budget, 4)
    proposals = session.parallel([("candidate", (), cap, i + 1, "") for i, cap in enumerate(caps)])
    session.candidates = [answer for answer, _ in proposals]
    prefix = tuple(range(len(session.steps)))
    first, vote = session.candidates[0], session.vote(session.candidates)
    indexed = encode([answer for answer, _ in proposals])
    session.alternatives = {"first": (first, prefix[:1]), "vote": (vote, prefix)}
    text, _ = session.call("selector", f"{session.task.text}\nSelect an existing answer. End with INDEX: 0, 1 or 2."
                           f"\nCandidates:\n{indexed}", cap, 30)
    idx = output_index(json_output(text, "INDEX"))
    selected = session.candidates[idx] if idx is not None and 0 <= idx < len(session.candidates) else None
    session.alternatives["selector"] = (selected if selected is not None else vote, (*prefix, len(session.steps) - 1))
    synthesis, _ = session.solve("coordinator", (), cap, 30,
                                 f"Check these candidates against the request and synthesize the best answer.\n{indexed}")
    final = synthesis if synthesis is not None else vote
    session.alternatives["synthesis"] = (final, (*prefix, len(session.steps) - 1))
    if session.task.paragraphs:
        ids = {i for answer in session.candidates if answer for i in answer["support"]}
        fused = context_session(session, ids)
        answer, _ = fused.solve("evidence-fusion", (), cap, 30,
                                "Resolve the question from the union of cited passages. Reassess the exact entity.")
        session.steps.extend(fused.steps)
        session.alternatives["evidence-fusion"] = (answer, (*prefix, len(session.steps) - 1))
    return final


def inferred_dependencies(graph, issues):
    missing = list(dict.fromkeys((item["source"], item["target"]) for item in issues
                                 if item["kind"] == "missing_dependency"))
    if missing:
        patched = dict(graph, edges=graph["edges"] + [{"source": src, "target": dst} for src, dst in missing])
        return patched
    return graph


def graph_validator(session, budget):
    prediction, text = session.solve("draft", (), budget, 0)
    graph = json_output(text, "FINAL")
    issues = graph_issues(graph, session.task.tool_ids)
    session.steps[-1]["graph_issues"] = issues
    if prediction is not None or not isinstance(graph, dict) or "nodes" not in graph:
        return prediction
    revised = session.prediction(inferred_dependencies(graph, issues))
    session.steps[-1]["deterministic_repair"] = revised is not None
    return revised


def adaptive_repair(session, budget, parse_plan):
    initial, remaining = budgets(budget, 2)
    draft, text = session.solve("draft", (), initial, 0)
    if session.task.family == "taskbench":
        graph = json_output(text, "FINAL")
        if isinstance(graph, dict) and "nodes" in graph:
            issues = graph_issues(graph, session.task.tool_ids)
            session.steps[-1]["routing_issues"] = issues
            if issues:
                repaired = session.prediction(inferred_dependencies(graph, issues))
                return repaired if repaired is not None else apply_graph_repair(
                    session, graph, remaining, 20, "Repair the observed dependency or argument problems.", issues)
        if draft is None:
            session.steps[-1]["routing_issues"] = [dict(kind="invalid_output")]
            return session.solve("format-retry", (), remaining, 20)[0]
    elif draft is None or not draft["answerable"] or not draft["support"]:
        session.steps[-1]["routing_issues"] = [dict(kind="missing_or_incomplete_evidence")]
        repaired = evidence_first(session, remaining, parse_plan)
        return repaired if repaired is not None else draft
    return draft


def graph_construction(session, budget, sequential=False):
    plan_cap, edge_cap, arg_cap, repair_cap = budgets(budget, 4)
    text, _ = session.call(
        "tool-planner", f"{session.task.text}\nIdentify the minimum required tool invocations. "
        'Return FINAL: {"task_steps":[],"nodes":[{"id":"n1","tool":"catalog ID","arguments":[]}],"edges":[]}.',
        plan_cap, 0,
    )
    plan = json_output(text, "FINAL")
    if graph_issues(plan, session.task.tool_ids):
        return session.solve("fallback", (), edge_cap + arg_cap + repair_cap, 20)[0]

    def expert(role, cap, instruction, findings=None):
        child = type(session)(session.task, session.complete, session.seed)
        extra = f"\nOther role's findings: {encode(findings)}" if findings is not None else ""
        reply, _ = child.call(role, f"{session.task.text}\n{instruction}\nInvocations:\n{encode(plan)}{extra}",
                              cap, 10 if role == "dependency-expert" else 11)
        return json_output(reply, "FINAL"), child.steps

    edge_instruction = 'Return only FINAL: [{"source":"invocation ID","target":"invocation ID"}] with required dependencies.'
    arg_instruction = ('Return only FINAL: {"invocation ID": [...]} with arguments for every invocation. '
                       'Reference earlier outputs as {"source_node":"invocation ID"} and use compatible parameter names.')
    if sequential:
        dependencies, edge_steps = expert("dependency-expert", edge_cap, edge_instruction)
        arguments, arg_steps = expert("parameter-expert", arg_cap, arg_instruction, dependencies)
    else:
        with ThreadPoolExecutor(2) as pool:
            edge_job = pool.submit(expert, "dependency-expert", edge_cap, edge_instruction)
            arg_job = pool.submit(expert, "parameter-expert", arg_cap, arg_instruction)
            dependencies, edge_steps = edge_job.result()
            arguments, arg_steps = arg_job.result()
    session.steps.extend(edge_steps + arg_steps)
    plan["edges"] = dependencies if isinstance(dependencies, list) else []
    ids = {node["id"] for node in plan["nodes"]}
    complete_args = (isinstance(arguments, dict) and arguments.keys() == ids
                     and all(isinstance(value, (list, dict)) for value in arguments.values()))
    if complete_args:
        for node in plan["nodes"]:
            node["arguments"] = arguments[node["id"]]
    issues = graph_issues(plan, session.task.tool_ids)
    if not complete_args:
        issues.append(dict(kind="parameter_expert_output_missing"))
    if not isinstance(dependencies, list):
        issues.append(dict(kind="dependency_expert_output_missing"))
    session.steps[-1]["graph_issues"] = issues
    plan = inferred_dependencies(plan, issues)
    remaining = graph_issues(plan, session.task.tool_ids)
    if not complete_args or not isinstance(dependencies, list):
        remaining.extend(item for item in issues if item["kind"].endswith("_output_missing"))
    if remaining:
        return apply_graph_repair(session, plan, repair_cap, 20, "Reconcile dependencies with argument sources.", remaining)
    return session.prediction(plan)


def context_session(session, ids):
    task = session.task
    passages = [p for p in task.paragraphs if p["id"] in ids]
    text = "\n\n".join(f"[{p['id']}] {p['title']}\n{p['text']}" for p in passages)
    task = replace(task, text=f"{task.request}\n\nPassages:\n{text}\n\n{MUSIQUE_CONTRACT}",
                   paragraphs=tuple(passages), paragraph_ids=frozenset(p["id"] for p in passages))
    return type(session)(task, session.complete, session.seed)


def evidence_filter(session, budget, gold_ids=None):
    if gold_ids is None:
        select_cap, budget = budgets(budget, 2)
        text, _ = session.call("evidence-selection", session.task.text +
                               "\nSelect relevant passage IDs. Return FINAL: [integer IDs].", select_cap, 10)
        value = json_output(text, "FINAL")
        gold_ids = (value if isinstance(value, list) and all(type(i) is int for i in value) else [])
    restricted = context_session(session, set(gold_ids))
    answer, _ = restricted.solve("evidence-answer", (), budget, 20)
    session.steps.extend(restricted.steps)
    return answer


def facts_from_reply(reply, paragraphs):
    by_id = {p["id"]: p for p in paragraphs}
    facts = []
    for value in reply if isinstance(reply, list) else ():
        keys = ("subject", "relation", "object", "evidence_span")
        if not isinstance(value, dict) or not all(isinstance(value.get(key), str) and value[key].strip()
                                                  for key in keys):
            continue
        source = value.get("source_paragraph_id")
        if type(source) is not int or source not in by_id:
            continue
        passage = by_id[source]
        if value["evidence_span"] in f"{passage['title']}\n{passage['text']}":
            facts.append({key: value[key] for key in (*keys, "source_paragraph_id")})
    return facts


def focused_passages(question, prior, paragraphs, limit=12):
    terms = set(re.findall(r"\w{3,}", question.casefold()))
    used = {fact["source_paragraph_id"] for facts in prior.values() for fact in facts}
    ranked = sorted(paragraphs, key=lambda p: (
        p["id"] not in used,
        -len(set(re.findall(r"\w{3,}", (p["title"] + " " + p["text"]).casefold())) & terms),
        p["id"],
    ))
    return [p["id"] for p in ranked[:max(limit, len(used))]]


def evidence_first(session, budget, parse_plan):
    plan_cap, evidence_cap, answer_cap, retry_cap = budgets(budget, 4)
    text, _ = session.call(
        "question-planner",
        f"{session.task.request}\nEnd with PLAN: "
        '[{"task":"specific evidence question","depends_on":[zero-based earlier step indices]}]. '
        'Use 1 to 4 steps and [] where independent.',
        plan_cap, 0,
    )
    plan = parse_plan(text) or [{"task": session.task.request, "depends_on": []}]
    findings = {}
    caps = budgets(evidence_cap, len(plan))
    while len(findings) < len(plan):
        ready = [i for i, unit in enumerate(plan) if i not in findings and set(unit["depends_on"]) <= findings.keys()]

        def extract(i):
            unit = plan[i]
            prior = {index: findings[index] for index in unit["depends_on"]}
            child = context_session(session, set(focused_passages(unit["task"], prior, session.task.paragraphs)))
            raw, _ = child.call(
                "evidence-worker",
                f"{child.task.text}\nFind facts for: {unit['task']}\nPrior findings: {encode(prior)}\n"
                'Return FINAL: [{"subject":"...", "relation":"...", "object":"...", '
                '"source_paragraph_id":0, "evidence_span":"exact quote from that passage"}].',
                caps[i], 10 + i,
            )
            child.steps[-1]["paragraph_ids"] = sorted(child.task.paragraph_ids)
            return facts_from_reply(json_output(raw, "FINAL"), child.task.paragraphs), child.steps

        with ThreadPoolExecutor(len(ready)) as pool:
            extracted = list(pool.map(extract, ready))
        for index, (facts, steps) in zip(ready, extracted):
            findings[index] = facts
            session.steps.extend(steps)

    ids = {fact["source_paragraph_id"] for facts in findings.values() for fact in facts}
    restricted = context_session(session, ids)
    answer, _ = restricted.solve("evidence-reasoner", (), answer_cap, 20,
                                 f"Resolve the question. Verify these facts against the passages:\n{encode(findings)}")
    session.steps.extend(restricted.steps)
    if answer is None or not answer["answerable"] or not answer["support"]:
        revised, _ = session.solve("evidence-retry", (), retry_cap, 30,
                                   f"Recheck unresolved links in the full passages before abstaining.\n{encode(findings)}")
        if revised is not None:
            return revised
    return answer
