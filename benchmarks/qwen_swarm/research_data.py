"""Pinned public datasets and private annotations for the Qwen Swarm research suite."""

import ast
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass, field
from hashlib import file_digest, sha256
from itertools import chain, islice, zip_longest
import json
import os
from pathlib import Path
import re
from shutil import copyfileobj
from tempfile import NamedTemporaryFile
from urllib.request import Request, urlopen
from zipfile import ZipFile


TASKBENCH = "d12764a8fa650f49f50507a02c3e707c71c67621"
MUSIQUE = "98f839bf2fd5319f5c688aed77901a6d5c30b3b9f9f691ab9a8ecafb045ee0cd"
WORKBENCH = "49c7dfd00c03d384ec59ea57374f50b766aa5613"
AGENT_SCALING = "8673d6a8d5a764a07b08e4283492380d80257223"
BROWSE_CORPUS = "b27b02bc3e45511b8b82a13e6f90ce761df726f6"
FINANCE_AGENT = "72239d10448c9dc9654f30466372fc932f8b509f"
DATASETS = ("taskbench", "musique-ans", "musique-full", "workbench", "plancraft", "browsecomp-plus", "finance-agent")
TOOL_DATASETS = ("workbench", "plancraft", "browsecomp-plus", "finance-agent")
BROWSE_SHARDS = tuple(f"data/train-{i:05d}-of-00007.parquet" for i in range(7))
DOMAINS = ("huggingface", "multimedia", "dailylifeapis")
WORK_DOMAINS = ("analytics", "calendar", "customer_relationship_manager", "email",
                "multi_domain", "project_management")
WORK_TABLES = ("analytics_data", "calendar_events", "customer_relationship_manager_data",
               "emails", "project_tasks")


@dataclass(frozen=True)
class Case:
    id: str
    group: str
    stratum: str
    prompt: str
    gold: dict
    features: dict = field(default_factory=dict)
    context: str = ""
    contract: str = ""
    setup: dict = field(default_factory=dict)

    def model_prompt(self):
        return self.prompt + self.context + self.contract


def sources(dataset):
    if dataset == "taskbench":
        root = f"https://huggingface.co/datasets/microsoft/Taskbench/resolve/{TASKBENCH}"
        return {f"data_{domain}/{name}": f"{root}/data_{domain}/{name}"
                for domain in DOMAINS for name in ("data.json", "tool_desc.json")}
    if dataset.startswith("musique-"):
        return {"musique_v1.0.zip":
                "https://drive.usercontent.google.com/download?id=1tGdADlNjWFaHLeZZGShh2IRcpO6Lv24h&export=download&confirm=t"}
    scaling_root = f"https://raw.githubusercontent.com/ybkim95/agent-scaling/{AGENT_SCALING}"
    if dataset == "plancraft":
        return {"tasks.json": f"{scaling_root}/datasets/plancraft-test.json"}
    if dataset == "browsecomp-plus":
        corpus = f"https://huggingface.co/datasets/Tevatron/browsecomp-plus-corpus/resolve/{BROWSE_CORPUS}"
        return {"tasks.json": f"{scaling_root}/datasets/browsecomp_plus_sampled_100.json",
                **{name: f"{corpus}/{name}" for name in BROWSE_SHARDS}}
    if dataset == "finance-agent":
        return {"public.csv": f"https://raw.githubusercontent.com/vals-ai/finance-agent/{FINANCE_AGENT}/data/public.csv"}
    root = f"https://raw.githubusercontent.com/olly-styles/WorkBench/{WORKBENCH}"
    files = [
        "LICENSE", "src/__init__.py", "src/evals/__init__.py", "src/evals/actions.py",
        "src/evals/evaluation.py", "data/raw/email_addresses.csv",
        "src/data_generation/__init__.py", "src/data_generation/data_generation_utils.py",
        *(f"src/tools/{name}.py" for name in (
            "__init__", "_utils", "analytics", "calendar", "company_directory", "customer_relationship_manager",
            "email", "project_management", "state", "tool", "toolkits")),
        *(f"data/processed/{name}.csv" for name in WORK_TABLES),
        *(f"data/processed/tasks_and_outcomes/{name}_tasks_and_outcomes.csv" for name in WORK_DOMAINS),
    ]
    return {name: f"{root}/{name}" for name in files}


def dataset_dir(cache, dataset):
    return Path(cache).resolve() / ("musique" if dataset.startswith("musique-") else dataset)


def file_hash(path):
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def fetch(cache, dataset, tasks_only=False):
    root = dataset_dir(cache, dataset)
    for name, url in sources(dataset).items():
        if tasks_only and name in BROWSE_SHARDS:
            continue
        target = root / name
        if target.is_file():
            if name == "musique_v1.0.zip" and file_hash(target) != MUSIQUE:
                raise ValueError(f"Incorrect MuSiQue archive SHA-256 at {target}")
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=target.parent, delete=False) as download:
            temp = Path(download.name)
        try:
            request = Request(url)
            if url.startswith("https://huggingface.co/") and (token := os.environ.get("HF_TOKEN")):
                request.add_unredirected_header("Authorization", f"Bearer {token}")
            with urlopen(request, timeout=120) as source, temp.open("wb") as stream:
                copyfileobj(source, stream)
            if name == "musique_v1.0.zip" and file_hash(temp) != MUSIQUE:
                raise ValueError("Incorrect MuSiQue archive SHA-256")
            temp.replace(target)
        finally:
            temp.unlink(missing_ok=True)
    return root


def fingerprint(cache, dataset, tasks_only=False):
    root = dataset_dir(cache, dataset)
    urls = {name: url for name, url in sources(dataset).items() if not tasks_only or name not in BROWSE_SHARDS}
    hashes = {name: file_hash(root / name) for name in urls}
    if dataset.startswith("musique-") and hashes["musique_v1.0.zip"] != MUSIQUE:
        raise ValueError("Incorrect MuSiQue archive SHA-256")
    return {name: {"source": url, "sha256": hashes[name]} for name, url in urls.items()}


def graph_features(nodes, edges):
    nodes, edges = set(nodes), set(edges)
    parents = {node: set() for node in nodes}
    for source, target in edges:
        parents[target].add(source)
    ancestors, depths = {}, {}
    while len(depths) < len(nodes):
        ready = [node for node in nodes - depths.keys() if parents[node] <= depths.keys()]
        if not ready:
            raise ValueError("Cyclic graph")
        for node in ready:
            depths[node] = 1 + max((depths[p] for p in parents[node]), default=0)
            ancestors[node] = parents[node].union(*(ancestors[p] for p in parents[node]))

    # Dilworth's theorem: maximum antichain size equals n minus the matching in the closure.
    matching = {}

    def augment(node, seen):
        for parent in sorted(ancestors[node] - seen):
            if parent in seen:
                continue
            seen.add(parent)
            if parent not in matching or augment(matching[parent], seen):
                matching[parent] = node
                return True
        return False

    n = len(nodes)
    width = n - sum(augment(node, set()) for node in sorted(nodes))
    depth = max(depths.values(), default=0)
    return dict(nodes=n, edges=len(edges), depth=depth, width=width,
                density=len(edges) / (n * (n - 1) / 2) if n > 1 else 0,
                shape="node" if n == 1 else "chain" if width == 1 else "dag")


def taskbench(root):
    for domain in DOMAINS:
        folder = root / f"data_{domain}"
        tools = json.loads((folder / "tool_desc.json").read_text(encoding="utf-8"))["nodes"]
        catalog = "\n\nAvailable tool catalog:\n" + json.dumps(tools, ensure_ascii=False) + "\n\n"
        named = domain == "dailylifeapis"
        tools_format = ('arguments is an array of {"name": "...", "value": "..."} objects or a named object.'
                        if named else "arguments must be an ordered array of values without field names.")
        single_input = tuple(tool["id"] for tool in tools if not named
                             and isinstance(tool.get("input-type"), list) and len(tool["input-type"]) == 1)
        tools_format += " Use <node-0>, <node-1>, etc. for outputs of zero-based entries in task_nodes."
        contract = ('Produce an object with task_steps (array of strings), task_nodes (array of objects with '
                    '"task" and "arguments"), and task_links (array of {"source": "tool", "target": "tool"}). '
                    f"Use the exact tool IDs from the catalog. In task_nodes, {tools_format}")
        ids = Counter()
        with (folder / "data.json").open(encoding="utf-8") as stream:
            for line in stream:
                raw = json.loads(line)
                case_id = f"{domain}/{raw['id']}"
                ids[case_id] += 1
                if ids[case_id] > 1:
                    case_id = f"{case_id}/{ids[case_id]}"
                nodes = [node["task"] for node in raw["task_nodes"]]
                edges = [(link["source"], link["target"]) for link in raw["task_links"]]
                try:
                    features = graph_features(nodes, edges) if len(nodes) == len(set(nodes)) else None
                except (KeyError, ValueError):
                    features = None
                if features is None:
                    features = {"shape": "unresolved", "nodes": len(nodes), "edges": len(edges)}
                prompt = f"User request:\n{raw['user_request']}"
                group = raw["user_request"].strip().casefold()
                gold = {key: raw[key] for key in ("task_steps", "task_nodes", "task_links")}
                yield Case(case_id, group, f"{domain}/{raw['type']}", prompt, gold, features, catalog, contract,
                           setup={"positional_single_inputs": single_input, "tool_ids": tuple(tool["id"] for tool in tools)})


def musique(root, variant):
    with ZipFile(root / "musique_v1.0.zip") as archive:
        with archive.open(f"data/musique_{variant}_v1.0_dev.jsonl") as stream:
            for line in stream:
                raw = json.loads(line)
                steps = raw["question_decomposition"]
                edges = [(int(parent) - 1, index) for index, step in enumerate(steps)
                         for parent in re.findall(r"#(\d+)\b", step["question"])]
                features = graph_features(range(len(steps)), edges)
                paragraphs = "\n\n".join(f"[{p['idx']}] {p['title']}\n{p['paragraph_text']}"
                                         for p in raw["paragraphs"])
                context = f"\n\nPassages:\n{paragraphs}\n\n"
                contract = ('Return {"answerable": true, "answer": "short answer", "support": [indices]}. '
                            'In "answer", write only the requested name, date, value, or short phrase. '
                            'For a date or year, omit parenthetical notes and descriptions. '
                            'Keep reasoning and explanations outside that field. Use "support" for paragraph IDs. '
                            'If the passages do not suffice, return {"answerable": false, "answer": "", "support": []}.')
                group = raw["id"]
                case_id = f"{group}/{'ans' if raw['answerable'] else 'unans'}"
                gold = dict(answers=[raw["answer"], *raw["answer_aliases"]], answerable=raw["answerable"],
                            support=[p["idx"] for p in raw["paragraphs"] if p["is_supporting"]])
                yield Case(case_id, group, f"{len(steps)}hop/{features['shape']}", raw["question"], gold,
                           features, context, contract, setup={"paragraphs": [
                               dict(id=p["idx"], title=p["title"], text=p["paragraph_text"])
                               for p in raw["paragraphs"]]})


def workbench(root):
    folder = root / "data/processed/tasks_and_outcomes"
    for domain in WORK_DOMAINS:
        with (folder / f"{domain}_tasks_and_outcomes.csv").open(encoding="utf-8", newline="") as stream:
            for index, raw in enumerate(csv.DictReader(stream)):
                actions = ast.literal_eval(raw["outcome"])
                yield Case(f"{domain}/{index}", raw["base_template"], domain, raw["task"],
                           dict(actions=actions),
                           dict(domains=len(ast.literal_eval(raw["domains"])), reference_actions=len(actions)))


def plancraft(root):
    instances = json.loads((root / "tasks.json").read_text(encoding="utf-8"))["instances"]
    for row in instances:
        target = row["target"]
        items = row["slotted_inventory"]
        inventory = ", ".join(f"{slot}: {item['type']} x{item['quantity']}"
                              for slot, item in sorted(items.items(), key=lambda entry: int(entry[0])))
        prompt = f"Craft an item of type {target}. Initial inventory by numeric slot: {inventory}."
        features = dict(recipe=row["recipe_type"])
        if row["optimal_path_length"] is not None:
            features["reference_actions"] = row["optimal_path_length"]
        yield Case(row["id"], target, row["complexity_split"], prompt, dict(impossible=row["impossible"]),
                   features, setup=dict(target=target, inventory=items))


def browsecomp(root):
    instances = json.loads((root / "tasks.json").read_text(encoding="utf-8"))["instances"]
    for row in instances:
        yield Case(str(row["index"]), str(row["index"]), row["category"] or "general", row["problem"],
                   dict(answer=row["answer"]))


def finance_agent(root):
    with (root / "public.csv").open(newline="", encoding="utf-8") as stream:
        for index, row in enumerate(csv.DictReader(stream)):
            case_id = f"fa-{index:04d}"
            rubric = json.loads(row["Rubric"]) if row["Rubric"].strip() else []
            yield Case(case_id, case_id, row["Question Type"] or "general", row["Question"],
                       dict(answer=row["Answer"], rubric=rubric))


def select(cases, split, limit, seed, case_limit=None, excluded_group_ids=(), excluded_case_ids=()):
    """Keep contrast pairs and repeated WorkBench templates in the same split."""
    groups = defaultdict(list)
    excluded = set(excluded_group_ids)
    rejected_cases = set(excluded_case_ids)
    for case in cases:
        if case.id in rejected_cases or (excluded and sha256(case.group.encode()).hexdigest() in excluded):
            continue
        bucket = int(sha256(f"{seed}/{case.group}".encode()).hexdigest(), 16) % 5
        if split == "all" or (bucket == 0) == (split == "dev"):
            groups[case.group].append(case)
    strata = defaultdict(list)
    for group in sorted(groups, key=lambda g: sha256(f"sample/{seed}/{g}".encode()).digest()):
        strata[groups[group][0].stratum].append(groups[group])
    rounds = zip_longest(*(strata[key] for key in sorted(strata)))
    selected = islice((group for group in chain.from_iterable(rounds) if group is not None), limit)
    if case_limit is not None:
        # Sample across templates inside the split before taking more cases from a template.
        cases = (case for batch in zip_longest(*selected) for case in batch if case is not None)
        return list(islice(cases, case_limit))
    return list(chain.from_iterable(selected))


def load(cache, dataset, split, limit, seed, case_limit=None, excluded_group_ids=(), excluded_case_ids=()):
    root = dataset_dir(cache, dataset)
    if dataset == "taskbench":
        records = taskbench(root)
    elif dataset in TOOL_DATASETS:
        records = {"workbench": workbench, "plancraft": plancraft,
                   "browsecomp-plus": browsecomp, "finance-agent": finance_agent}[dataset](root)
    else:
        records = musique(root, dataset.removeprefix("musique-"))
    cases = select(records, split, limit, seed, case_limit, excluded_group_ids, excluded_case_ids)
    if not cases or len({case.id for case in cases}) != len(cases):
        raise ValueError("Expected a nonempty selection with distinct case IDs")
    return cases
