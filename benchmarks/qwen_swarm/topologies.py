"""Qwen-only experimental topologies. Gold labels are used by the evaluator."""
from concurrent.futures import ThreadPoolExecutor
import json

import benchmark
from campaign import tagged_json

ARMS = ("solo", "loop", "best-of-n", "mapreduce", "verifier", "dag", "blackboard", "teams")
DEFAULT_ARMS = ARMS[:6]


def valid(value, targets, documents):
    if documents:
        return (isinstance(value, list) and all(isinstance(k, str) and k in targets for k in value)
                and value == sorted(set(value)))
    return type(value) is int and value >= 0


class Session:
    parse_selection = staticmethod(tagged_json)

    def __init__(self, task, complete, seed):
        self.task, self.complete, self.seed = task, complete, seed
        self.steps = []

    def completion(self, role):
        return self.complete

    def call(self, role, prompt, cap, offset):
        try:
            text, usage = self.completion(role)(prompt, cap, self.seed + offset)
        except (OSError, RuntimeError, ValueError) as exc:
            self.steps.append(dict(role=role, cap=cap, offset=offset, text="", error=benchmark.error_label(exc)))
            return "", cap
        self.steps.append(dict(role=role, cap=cap, offset=offset, text=text, **usage))
        return text, usage["output_tokens"]

    def solve(self, role, targets, cap, offset, extra=""):
        if cap <= 0:
            return None, ""
        task = self.task
        contract = ("a sorted JSON array of certified target IDs, e.g. []" if task.family == "documents"
                    else "a bare nonnegative integer, with no braces, key, quotes or units")
        prompt = task.prompt(targets) + "\n" + extra + "\nEnd with FINAL: followed by " + contract + "."
        seen, available = set(), set(targets)
        if task.family == "ontology":
            prompt += '\nTo read one available record end with CALL: "record ID". Start from the targets.'
        while cap > 0:
            text, spent = self.call(role, prompt, cap, offset)
            cap -= max(1, spent)
            value = tagged_json(text, "FINAL")
            if valid(value, targets, task.family == "documents"):
                return value, text
            read = tagged_json(text, "CALL")
            if task.family != "ontology" or not isinstance(read, str) or read not in available or read in seen:
                break
            seen.add(read)
            node = task.nodes[read]
            self.steps[-1]["read"] = read
            available.update(node["upstream"])
            prompt += f"\nRead {read}: {json.dumps(node)}"
        return None, text

    def parallel(self, specs):
        def branch(spec):
            child = Session(self.task, self.complete, self.seed)
            result = child.solve(*spec)
            return result, child.steps
        with ThreadPoolExecutor(min(4, len(specs))) as pool:
            branches = list(pool.map(branch, specs))
        for _, steps in branches:
            self.steps.extend(steps)
        return [r for r, _ in branches]

    def execute(self, arm, budget):
        task, targets = self.task, self.task.targets
        if arm == "solo":
            return self.solve("final", targets, budget, 0)[0]
        if arm in ("loop", "verifier", "adaptive"):
            caps = benchmark.budgets(budget, 3 if arm == "verifier" else 2)
            value, draft = self.solve("draft", targets, caps[0], 0)
            if arm == "adaptive":
                reads = {s["read"] for s in self.steps if "read" in s}
                required = set(targets)
                for k in reads:
                    required.update(task.nodes[k]["upstream"])
                covered = task.family != "ontology" or required <= reads
                if value is not None and covered and self.steps[-1].get("finish") != "length":
                    return value
                if not covered:
                    prior = {k: task.nodes[k] for k in sorted(reads)}
                    return self.mapreduce(caps[-1], "Earlier attempt and collected evidence:\n"
                                          + draft + "\n" + json.dumps(prior))
            history = "Review and correct your previous work:\n" + draft
            if arm == "verifier":
                critique, _ = self.call("verification", task.prompt(targets) + "\nFind concrete errors:\n" + draft,
                                        caps[1], 10)
                history += "\nVerifier: " + critique
            if task.family == "ontology":
                history += "\nPrevious reads: " + json.dumps({s["read"]: task.nodes[s["read"]]
                                                               for s in self.steps if "read" in s})
            return self.solve("final", targets, caps[-1], 20, history)[0]
        if arm == "mapreduce":
            return self.mapreduce(budget)
        if arm == "teams":
            return self.execute_teams(budget)
        if arm == "best-of-n":
            caps = benchmark.budgets(budget, 4)
            results = self.parallel([("candidate", targets, cap, i + 1, "") for i, cap in enumerate(caps[:3])])
            return self.select(results, caps[-1])
        if arm in ("blackboard", "dag"):
            return self.graph(arm, budget)
        raise ValueError(arm)

    def mapreduce(self, budget, extra=""):
        targets = self.task.targets
        caps = benchmark.budgets(budget, len(targets))
        results = self.parallel([("partition", [k], c, 100+i, extra) for i, (k, c) in enumerate(zip(targets, caps))])
        values = [value for value, _ in results]
        self.partitions = dict(zip(targets, values))
        if None in values:
            return None
        if self.task.family == "documents":
            return sorted(k for subset in values for k in subset)
        return sum(values)

    def select(self, results, cap):
        self.candidates = [v for v, _ in results]
        text, _ = self.call("selector", self.task.prompt(self.task.targets)
                            + "\nChoose an existing proposal. End with INDEX: 0, 1 or 2.\n"
                            + json.dumps([t for _, t in results]), cap, 30)
        idx = self.parse_selection(text, "INDEX")
        return self.candidates[idx] if type(idx) is int and 0 <= idx < len(results) else None

    def execute_teams(self, budget):
        caps = benchmark.budgets(budget, 7)
        drafts = self.parallel([("team-draft", self.task.targets, caps[i], i, "") for i in range(3)])
        revised = self.parallel([("team-review", self.task.targets, caps[3+i], 10+i,
                                  "Check and correct this teammate's proposal:\n" + draft)
                                 for i, (_, draft) in enumerate(drafts)])
        return self.select(revised, caps[-1])

    def graph(self, arm, budget):
        task = self.task
        # Discover indirect record IDs through public reads before scheduling.
        visible = {} if task.family == "ontology" else task.nodes
        if task.family == "ontology":
            available = set(task.targets)
            while available and budget > 32:
                text, used = self.call("discovery", "Select one record to read. Available IDs: "
                                       + json.dumps(sorted(available)) + '\nEnd with CALL: "ID".',
                                       min(128, budget), 50 + len(visible))
                budget -= max(used, 1)
                k = tagged_json(text, "CALL")
                if not isinstance(k, str) or k not in available:
                    return None
                self.steps[-1]["read"] = k
                visible[k] = task.nodes[k]
                available.update(visible[k]["upstream"])
                available.difference_update(visible)
            if available:
                return None
        deps = {k: v["upstream"] for k, v in visible.items()}
        board = {}
        if arm == "dag":
            text, used = self.call("planner", "Plan simultaneous batches. Every prerequisite must be in an earlier "
                                   "batch. End with PLAN: <JSON array of arrays of IDs>. Prerequisites: "
                                   + json.dumps(deps), max(1, budget // 4), 70)
            budget -= max(1, used)
            plan = tagged_json(text, "PLAN")
            if not isinstance(plan, list):
                return None
        else:
            plan = []
            remaining = set(deps)
            while remaining:
                ready = sorted(k for k in remaining if not remaining.intersection(deps[k]))
                plan.append(ready)
                remaining.difference_update(ready)
        if budget < len(deps):
            return None
        cap = budget // len(deps)
        for group in plan:
            if (not isinstance(group, list) or not group or not all(isinstance(k, str) for k in group)
                    or len(group) != len(set(group)) or any(k not in deps or k in board
                    or any(p not in board for p in deps[k]) for k in group)):
                self.dependency_violations = 1
                return None
            def compute(k):
                facts = board if arm == "blackboard" else {p: board[p] for p in deps[k]}
                quantity = "certification (0 or 1)" if task.family == "documents" else "numeric value"
                prompt = (task.rule + f"\nCompute this node's {quantity}. End with FINAL: followed by a bare integer."
                          + f"\nNode {k}: {json.dumps(visible[k])}\nPrior values: {json.dumps(facts)}")
                child = Session(task, self.complete, self.seed)
                text, _ = child.call("node", prompt, cap, 100 + list(deps).index(k))
                child.steps[-1]["node"] = k
                return k, tagged_json(text, "FINAL"), child.steps
            with ThreadPoolExecutor(min(4, len(group))) as pool:
                results = list(pool.map(compute, group))
            for _, _, steps in results:
                self.steps.extend(steps)
            for k, value, _ in results:
                if type(value) is not int or value < 0 or (task.family == "documents" and value > 1):
                    return None
                board[k] = value
        if board.keys() != deps.keys():
            self.dependency_violations = 1
            return None
        return task.aggregate(board)
