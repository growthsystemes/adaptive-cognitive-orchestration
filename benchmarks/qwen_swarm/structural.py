"""Seeded V2 case generator. Public tasks and private node labels are separate."""
from dataclasses import dataclass
import json
import random

FAMILIES = ("stock", "process", "graph", "documents", "ontology")
WIDTHS = (1, 2, 4, 8)
SIZES = (8, 16, 32)
RULES = {
    "stock": (
        "Each depot receives the sum of its listed upstream allocations plus its receipt. "
        "Release the nonnegative remainder after deducting confirmed reservations.",
        "Add incoming allocations to on-hand units and dispatch at most the local truck capacity."),
    "process": (
        "Each queue receives the sum of predecessor regular backlogs plus new regular orders. "
        "Urgent orders consume service capacity first. Return the remaining regular backlog.",
        "Each assembly stage consumes one item from every upstream stage per finished kit. "
        "Take the minimum upstream output (zero at a source), add ready kits and release up to the throughput limit."),
    "graph": (
        "Each source starts with its offered path capacity. Else take the best upstream path capacity. "
        "Limit it by the local edge capacity; a closed edge has capacity zero.",
        "Each source starts at distance zero. Else take the shortest upstream distance. "
        "Add the local transit time including any delay."),
    "documents": (
        "For the exact subsidiary use signed audits on or before the review day. Inspect the latest eligible "
        "day. A missing audit, conflicting scores that day, or a score under the minimum blocks certification. "
        "Every required upstream dossier must also be certified.",
        "For the exact subsidiary and jurisdiction find permits covering the review day, inclusive. "
        "At least one grant and no active revocation are required. At least one upstream endorsement "
        "must also be certified, except that a source needs only local validity."),
    "ontology": (
        "Read each record by ID. Its effective priority is the greatest of its own priority and the effective "
        "priorities of its referenced records.",
        "Read each record by ID. Its effective rating is the smallest of its own rating and the effective "
        "ratings of its referenced records."),
}


@dataclass
class Task:
    id: str
    family: str
    template: str
    rule: str
    nodes: dict
    labels: dict
    targets: list
    features: dict

    def aggregate(self, values):
        if self.family == "documents":
            return sorted(k for k in self.targets if values[k] == 1)
        return sum(values[k] for k in self.targets)

    def partition_answer(self, values, targets):
        if self.family == "documents":
            return sorted(k for k in targets if values[k] == 1)
        return sum(values[k] for k in targets)

    def partition(self, targets):
        """Public predecessor closure for partitioned inputs."""
        selected = set()
        todo = list(targets)
        while todo:
            k = todo.pop()
            if k not in selected:
                selected.add(k)
                todo.extend(self.nodes[k]["upstream"])
        return {k: v for k, v in self.nodes.items() if k in selected}

    def prompt(self, targets):
        output = ("sorted JSON array of certified target IDs" if self.family == "documents"
                  else "integer sum of target values")
        sources = ("Read every target and its full transitive set of upstream records using the read-only lookup."
                   if self.family == "ontology"
                   else json.dumps(self.partition(targets), separators=(",", ":")))
        return f"{self.rule}\nTargets {json.dumps(targets)}. Return the {output}.\n{sources}"


def local_rule(family, holdout, rng, parents):
    a, b = rng.randint(2, 14), rng.randint(2, 14)
    if family == "stock":
        names = ("on_hand", "truck_capacity") if holdout else ("receipt", "confirmed")
        total = sum(parents) + a
        return dict(zip(names, (a, b))), min(total, b) if holdout else max(0, total - b)
    if family == "process":
        if holdout:
            return {"ready_kits": a, "throughput": b}, min(b, min(parents, default=0) + a)
        urgent = rng.randrange(8)
        regular_backlog = max(0, sum(parents) + a - max(0, b - urgent))
        return {"regular_orders": a, "urgent_orders": urgent, "service_capacity": b}, regular_backlog
    if family == "graph":
        if holdout:
            return {"transit": a, "delay": b}, min(parents, default=0) + a + b
        closed = rng.random() < 0.1
        return {"offer": a, "capacity": b, "closed": closed}, 0 if closed else min(max(parents, default=a), b)
    if family == "documents":
        company = f"S{rng.randrange(1000, 9999)}"
        day = 15 + b
        issue = rng.randrange(16)
        if holdout:
            place = rng.choice(("North", "South"))
            records = [
                dict(company=company, jurisdiction=place, start=day-5, end=day+a, decision="grant"),
                dict(company=company+"B", jurisdiction=place, start=day-3, end=day+1, decision="revoke"),
                dict(company=company, jurisdiction=place, start=day+1, end=day+3, decision="revoke"),
            ]
            if issue == 0:
                records[0]["end"] = day-1
            elif issue == 1:
                records[1]["company"] = company
            rng.shuffle(records)
            return dict(subsidiary=company, jurisdiction=place, review_day=day, permits=records), int(
                issue > 1 and (not parents or any(parents)))
        minimum = 50+b
        records = [
            dict(company=company, signed=True, day=day-1, score=minimum+a),
            dict(company=company+"B", signed=True, day=day-1, score=minimum-1),
            dict(company=company, signed=False, day=day, score=minimum-2),
            dict(company=company, signed=True, day=day+1, score=minimum-3),
        ]
        if issue == 0:
            records[0]["signed"] = False
        elif issue == 1:
            records[1]["company"] = company
        rng.shuffle(records)
        return dict(subsidiary=company, review_day=day, minimum=minimum, audits=records), int(issue > 1 and all(parents))
    return ({"rating": a}, min([a, *parents])) if holdout else ({"priority": a}, max([a, *parents]))


def generate(family, split, size, width, slot, coupling=0.0):
    if split not in ("dev", "holdout") or width < 1 or size < width or size % width or not 0 <= coupling <= 1:
        raise ValueError("Invalid split, width, size or coupling")
    key = f"{split}-{family}-{size}-{width}-{slot}"
    rng = random.Random(f"{split}-{family}-{size}-{slot}")
    edges = random.Random("edges-" + key)
    ids = rng.sample(range(10000, 99999), size)
    nodes, labels, previous = {}, {}, []
    cross = 0
    holdout = split == "holdout"
    for start in range(0, size, width):
        level = []
        for lane in range(width):
            k = f"R{ids[start + lane]}"
            parents = [previous[lane]] if previous else []
            if previous and width > 1 and edges.random() < coupling:
                parents.append(previous[(lane + 1) % width])
                cross += 1
            fields, labels[k] = local_rule(family, holdout, rng, [labels[p] for p in parents])
            nodes[k] = dict(upstream=parents, **fields)
            level.append(k)
        previous = level
    features = dict(parallel_width=width, dependency_depth=size // width, operations=size,
                    cross_edges=cross, coupling=cross / max(size-width, 1),
                    tool_complexity=size if family == "ontology" else 0,
                    verifiability="exact", context_bytes=len(json.dumps(nodes).encode()))
    task = Task(f"{key}-c{coupling:g}", family, f"{family}-{split}", RULES[family][holdout],
                nodes, labels, previous, features)
    closures = [set(task.partition([k])) for k in previous]
    pairs = width * (width - 1) // 2
    independent = sum(a.isdisjoint(b) for i, a in enumerate(closures) for b in closures[i+1:])
    features["independent_target_pair_fraction"] = independent / pairs if pairs else None
    features["stateful_operations"] = sum(bool(node["upstream"]) for node in nodes.values())
    if family == "graph":
        paths = {}
        for k, node in nodes.items():
            paths[k] = sum(paths[p] for p in node["upstream"]) if node["upstream"] else 1
        features["candidate_paths_before_filtering"] = sum(paths[k] for k in previous)
    return task


def corpus(split, coupling=0.0, sizes=SIZES, widths=WIDTHS):
    return [generate(family, split, n, w, slot, coupling) for family in FAMILIES
            for n in sizes for w in widths for slot in range(2)]
