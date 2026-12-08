"""Deterministic public-benchmark scores used by the paired runner."""

from collections import Counter
import json
import re
import string

from research_graph import graph_issues, normalize_invocation_edges, normalize_reference_edges, reference_view

DATE_QUESTION = re.compile(r"^(?:when\b|(?:in |on )?(?:what|which) (?:year|date)\b)", re.IGNORECASE)
DATE_WITH_NOTE = re.compile(r"(?P<date>\d{4}(?:-\d{2}-\d{2})?)\s+\([^()\d]+\)")
ANSWER_NOTE = re.compile(r"\s+\(|\s+[–—-]\s+|\s*\n\s*")
EXPLANATION_FIELD = re.compile(r"(?:\s+[–—-]\s+|\s*\n\s*)(?:explanation|justification|reason)\s*:",
                               re.IGNORECASE)


def f1(predicted, expected):
    p, e = Counter(predicted), Counter(expected)
    denominator = sum(p.values()) + sum(e.values())
    return 2 * sum((p & e).values()) / denominator if denominator else 1.0


def is_strings(values):
    return isinstance(values, list) and all(isinstance(value, str) for value in values)


def taskbench_prediction(value, named, positional_single_inputs=(), *, tool_ids=(), quality=False):
    if quality and isinstance(value, dict) and "nodes" in value:
        value = normalize_invocation_edges(value)
        if graph_issues(value, tool_ids):
            return None
        projected = taskbench_prediction(reference_view(value), named, positional_single_inputs)
        return dict(projected, invocation_graph=value) if projected is not None else None
    if not isinstance(value, dict) or not is_strings(value.get("task_steps")):
        return None
    nodes, links = value.get("task_nodes"), value.get("task_links")
    if not isinstance(nodes, list) or not isinstance(links, list):
        return None
    normalized_nodes = []
    for node in nodes:
        if (not isinstance(node, dict) or not isinstance(node.get("task"), str)
                or not isinstance(node.get("arguments"), (list, dict))):
            return None
        arguments = node["arguments"]
        if isinstance(arguments, list):
            for arg in arguments:
                # The scorer uses explicit names as hash keys when present.
                has_name = isinstance(arg, dict) and "name" in arg
                if has_name and not isinstance(arg["name"], str):
                    return None
                if named and (not has_name or not any(key in arg for key in ("value", "from", "value_from_node"))):
                    return None
        if (not named and node["task"] in positional_single_inputs
                and isinstance(arguments, dict) and len(arguments) == 1):
            node = dict(node, arguments=list(arguments.values()))
        normalized_nodes.append(node)
    if any(not isinstance(link, dict) or any(not isinstance(link.get(key), str)
                                            for key in ("source", "target")) for link in links):
        return None
    prediction = dict(value, task_nodes=normalized_nodes)
    return normalize_reference_edges(prediction) if quality else prediction


def plan_tokens(plan):
    nodes = [node["task"] for node in plan["task_nodes"]]
    unique = len(nodes) == len(set(nodes))

    def reference(match):
        index = int(match[1])
        return f"<tool:{nodes[index]}>" if unique and index < len(nodes) else match[0]

    arguments = []
    for node in plan["task_nodes"]:
        params = node["arguments"]
        entries = params.items() if isinstance(params, dict) else enumerate(params)
        for index, arg in entries:
            name, value = index, arg
            if isinstance(params, list) and isinstance(arg, dict) and "name" in arg:
                name = arg["name"]
                if "value" in arg:
                    value = arg["value"]
                elif isinstance(source := arg.get("from", arg.get("value_from_node")), str):
                    value = f"<tool:{source}>"
            if isinstance(value, str):
                value = re.sub(r"<node-(\d+)>", reference, value)
            arguments.append((node["task"], name, json.dumps(value, sort_keys=True, ensure_ascii=False)))
    edges = [(link["source"], link["target"]) for link in plan["task_links"]]
    return nodes, edges, arguments


def taskbench_score(prediction, gold):
    expected = plan_tokens(gold)
    actual = plan_tokens(prediction) if prediction is not None else ([], [], [])
    scores = {key: f1(p, e) if prediction is not None else 0
              for key, p, e in zip(("node_f1", "edge_f1", "parameter_f1"), actual, expected)}
    steps = lambda plan: re.findall(r"\w+", " ".join(plan["task_steps"]).casefold())
    scores["step_token_f1"] = f1(steps(prediction), steps(gold)) if prediction is not None else 0
    return prediction is not None and all(score == 1 for key, score in scores.items()
                                          if key != "step_token_f1"), scores


def normalized_answer(value):
    no_punct = value.lower().translate(str.maketrans("", "", string.punctuation))
    return re.sub(r"\b(a|an|the)\b", " ", no_punct).split()



def separate_repeated_explanation(answer, explanation):
    """Remove a suffix only if the model explicitly repeats it in the explanation field."""
    if not isinstance(explanation, str) or not explanation.strip():
        return answer
    marker = EXPLANATION_FIELD.search(answer)
    if marker is not None:
        prefix = answer[:marker.start()].strip()
        expected = " ".join(explanation.split()).rstrip(".")
        suffix = " ".join(answer[marker.end():].split()).rstrip(".")
        if prefix and suffix == expected:
            return prefix
    return answer

def musique_prediction(value, question="", *, paragraph_ids=None, quality=False):
    if quality and isinstance(value, dict):
        if "supporting_paragraph_ids" in value:
            if "support" in value and value["support"] != value["supporting_paragraph_ids"]:
                return None
            value = dict(value, support=value["supporting_paragraph_ids"])
            del value["supporting_paragraph_ids"]
    if (isinstance(value, dict) and type(value.get("answerable")) is bool
            and isinstance(value.get("answer"), str) and isinstance(value.get("support"), list)
            and all(type(idx) is int and idx >= 0 for idx in value["support"])):
        if quality:
            ids = value["support"]
            if len(set(ids)) != len(ids) or (paragraph_ids is not None and not set(ids) <= paragraph_ids):
                return None
            if not value["answerable"] and (value["answer"].strip() or ids):
                return None
            if value["answerable"] and not value["answer"].strip():
                return None
            answer = separate_repeated_explanation(value["answer"].strip(), value.get("explanation"))
            return dict(value, answer=answer, support=sorted(ids))
        if value["answerable"] and DATE_QUESTION.match(question.lstrip()):
            if match := DATE_WITH_NOTE.fullmatch(value["answer"].strip()):
                return dict(value, answer=match["date"])
        return value
    return None


def musique_score(prediction, gold, *, format_diagnostics=False):
    sufficiency = prediction is not None and prediction["answerable"] == gold["answerable"]
    scores = dict(sufficiency=float(sufficiency))
    if not gold["answerable"]:
        abstained = sufficiency and not prediction["answer"].strip() and not prediction["support"]
        return bool(abstained), scores
    em = answer_f1 = support_f1 = 0.0
    if prediction is not None:
        answer = normalized_answer(prediction["answer"])
        aliases = [normalized_answer(alias) for alias in gold["answers"]]
        em = float(answer in aliases)
        answer_f1 = max(f1(answer, alias) for alias in aliases)
        support_f1 = f1(set(prediction["support"]), set(gold["support"]))
    scores.update(answer_em=em, answer_f1=answer_f1, support_f1=support_f1)
    if format_diagnostics:
        prefix = normalized_answer(ANSWER_NOTE.split(prediction["answer"], 1)[0]) if prediction is not None else []
        aliases = [normalized_answer(alias) for alias in gold["answers"]]
        scores["diagnostic_prefix_answer_em"] = float(sufficiency and prefix in aliases)
        scores["diagnostic_answer_note"] = float(prediction is not None and bool(ANSWER_NOTE.search(prediction["answer"])))
    return sufficiency and bool(em), scores
