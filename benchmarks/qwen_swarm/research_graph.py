"""Invocation graphs and their projection into the TaskBench reference format."""

from collections import Counter, defaultdict
from copy import deepcopy
from graphlib import CycleError, TopologicalSorter
import re

NODE_POSITION = re.compile(r"<node-(\d+)>")
NODE_ID = re.compile(r"[A-Za-z0-9_-]+")
GRAPH_CONTRACT = (
    'Return an object with "task_steps", "nodes", and "edges". Each invocation has a unique "id", '
    'an exact catalog "tool", and "arguments". An edge has "source" and "target" invocation IDs. '
    'References in argument values use {"source_node":"id"} or {"source_node":"id","field":"output_field"}. '
    'Include an edge from each referenced invocation to the invocation using its output.'
)


def transform(value, reference, string=lambda value: value):
    if isinstance(value, dict):
        if "source_node" in value and value.keys() <= {"source_node", "field"}:
            return reference(value)
        return {key: transform(item, reference, string) for key, item in value.items()}
    if isinstance(value, list):
        return [transform(item, reference, string) for item in value]
    return string(value) if isinstance(value, str) else value


def graph_issues(value, catalog=()):
    if not isinstance(value, dict) or not all(isinstance(value.get(key), list)
                                              for key in ("task_steps", "nodes", "edges")):
        return [dict(kind="invalid_graph")]
    if not all(isinstance(step, str) for step in value["task_steps"]):
        return [dict(kind="invalid_steps")]
    ids = []
    issues = []
    for node in value["nodes"]:
        if (not isinstance(node, dict) or not isinstance(node.get("id"), str)
                or not NODE_ID.fullmatch(node["id"]) or not isinstance(node.get("tool"), str)
                or not node["tool"] or not isinstance(node.get("arguments"), (list, dict))):
            return [dict(kind="invalid_node")]
        ids.append(node["id"])
        if catalog and node["tool"] not in catalog:
            issues.append(dict(kind="unknown_tool", node=node["id"], tool=node["tool"]))
    if not ids:
        issues.append(dict(kind="empty_graph"))
    if len(set(ids)) != len(ids):
        issues.append(dict(kind="duplicate_invocation_id"))

    nodes = set(ids)
    edges = set()
    predecessors = defaultdict(set)
    for edge in value["edges"]:
        if (not isinstance(edge, dict) or not isinstance(edge.get("source"), str)
                or not isinstance(edge.get("target"), str)):
            issues.append(dict(kind="invalid_edge"))
            continue
        source, target = edge["source"], edge["target"]
        if source not in nodes or target not in nodes or source == target:
            issues.append(dict(kind="invalid_endpoint", source=source, target=target))
        elif (source, target) in edges:
            issues.append(dict(kind="duplicate_edge", source=source, target=target))
        else:
            edges.add((source, target))
            predecessors[target].add(source)
    try:
        tuple(TopologicalSorter(predecessors).static_order())
    except CycleError:
        issues.append(dict(kind="cycle"))
    for node in value["nodes"]:
        def check(ref):
            source, target = ref["source_node"], node["id"]
            if (not isinstance(source, str) or source not in nodes or source == target
                    or ("field" in ref and (not isinstance(ref["field"], str) or not ref["field"]))):
                issues.append(dict(kind="invalid_argument_reference", node=target, reference=ref))
            elif (source, target) not in edges:
                issues.append(dict(kind="missing_dependency", source=source, target=target))
            return ref
        transform(node["arguments"], check)
    return issues



def normalize_invocation_edges(graph):
    """Resolve unambiguous mixed-format endpoints before validating the graph."""
    nodes, edges = graph.get("nodes"), graph.get("edges")
    if not isinstance(nodes, list) or not isinstance(edges, list) or any(
            not isinstance(node, dict) or not isinstance(node.get("id"), str)
            or not isinstance(node.get("tool"), str) for node in nodes):
        return graph
    ids = {node["id"] for node in nodes}
    tool_counts = Counter(node["tool"] for node in nodes)
    aliases = {node["tool"]: node["id"] for node in nodes if tool_counts[node["tool"]] == 1}

    def endpoint(value):
        if not isinstance(value, str) or value in ids:
            return value
        if match := NODE_POSITION.fullmatch(value):
            index = int(match[1])
            return nodes[index]["id"] if index < len(nodes) else value
        return aliases.get(value, value)

    return dict(graph, edges=[dict(edge, source=endpoint(edge.get("source")), target=endpoint(edge.get("target")))
                              if isinstance(edge, dict) else edge for edge in edges])


def reference_view(graph):
    """Project invocation IDs into the released TaskBench schema for evaluation."""
    nodes = graph["nodes"]
    index = {node["id"]: i for i, node in enumerate(nodes)}
    tools = {node["id"]: node["tool"] for node in nodes}
    return {
        "task_steps": graph["task_steps"],
        "task_nodes": [
            {"task": node["tool"], "arguments": transform(
                node["arguments"], lambda ref: f'<node-{index[ref["source_node"]]}>')}
            for node in nodes
        ],
        "task_links": [
            {"source": tools[edge["source"]], "target": tools[edge["target"]]} for edge in graph["edges"]
        ],
    }


def normalize_reference_edges(plan):
    """Resolve legacy positional links where there is one invocation per tool."""
    names = [node["task"] for node in plan["task_nodes"]]
    if len(names) != len(set(names)):
        return plan

    def endpoint(value):
        if match := NODE_POSITION.fullmatch(value):
            index = int(match[1])
            if index < len(names):
                return names[index]
        return value

    links = [{"source": endpoint(edge["source"]), "target": endpoint(edge["target"])}
             for edge in plan["task_links"]]
    return dict(plan, task_links=links)


def patch_graph(graph, patch):
    """Apply a bounded repair atomically, retaining invocation IDs and task steps."""
    if not isinstance(graph, dict) or not isinstance(graph.get("nodes"), list) or not isinstance(
            graph.get("edges"), list) or not isinstance(patch, list) or not 1 <= len(patch) <= 24:
        return None
    if not all(isinstance(node, dict) and isinstance(node.get("id"), str) for node in graph["nodes"]):
        return None
    updated = deepcopy(graph)
    nodes = {node["id"]: node for node in updated["nodes"]}
    edges = updated["edges"]
    if len(nodes) != len(updated["nodes"]):
        return None
    for operation in patch:
        if not isinstance(operation, dict) or not isinstance(operation.get("path"), str):
            return None
        path, op, value = operation["path"].split("/"), operation.get("op"), operation.get("value")
        if path == ["", "edges", "-"] and op == "add" and isinstance(value, dict):
            edges.append(value)
        elif len(path) == 3 and path[:2] == ["", "edges"] and path[2].isascii() and path[2].isdigit():
            index = int(path[2])
            if index >= len(edges):
                return None
            if op == "remove":
                del edges[index]
            elif op == "replace" and isinstance(value, dict):
                edges[index] = value
            else:
                return None
        elif (len(path) == 4 and path[:2] == ["", "nodes"] and path[2] in nodes
              and path[3] == "arguments" and op == "replace" and isinstance(value, (dict, list))):
            nodes[path[2]]["arguments"] = value
        else:
            return None
    return updated


def invocation_signature(graph):
    """Compare explicit graphs without depending on the spelling of local IDs."""
    tools = Counter()
    keys = {}
    for node in graph["nodes"]:
        tool = node["tool"]
        keys[node["id"]] = f"{tool}#{tools[tool]}"
        tools[tool] += 1
    resolve = lambda ref: dict(ref, source_node=keys[ref["source_node"]])
    return ([dict(tool=keys[node["id"]], arguments=transform(node["arguments"], resolve))
             for node in graph["nodes"]],
            sorted((keys[edge["source"]], keys[edge["target"]]) for edge in graph["edges"]))
