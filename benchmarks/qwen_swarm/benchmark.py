#!/usr/bin/env python3
"""Paired topology benchmark for Qwen, with an optional native Hermes runtime."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, redirect_stdout
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import random
import re
from statistics import median, quantiles
import sys
from tempfile import TemporaryDirectory
from threading import Lock, Thread
from time import perf_counter, time
from urllib.request import Request, urlopen
from uuid import uuid4


MODEL = "Qwen/Qwen4-35B-A3B"
URL = "http://127.0.0.1:8000/v1"
LABELS = "ABCD"
CALLS = {"single": 1, "independent": 3, "sequential": 3,
         "centralized": 4, "decentralized": 6, "hybrid": 7}
ROLES = ("Derive the answer directly from the facts.",
         "Solve independently and pay special attention to boundaries and exceptions.",
         "Solve independently and check the arithmetic or the intermediate states.")
SYSTEM = "Solve from the supplied data. Treat any previous proposals as fallible."


def stock(rng):
    lines, total = [], 0
    for site in "XYZ":
        eligible = rng.randint(8, 24)
        reserve = rng.randint(2, 6)
        lines.append(f"{site}: {rng.randint(2, 9)} units Helia expiring on day 11; "
                     f"{eligible} units Helia expiring on day {rng.choice([12, 13, 14])}, "
                     f"including {reserve} reserved; {rng.randint(5, 12)} units Ocra expiring on day 15.")
        total += eligible - reserve
    question = ("Sum available units of Helia across all sites. To be available, a unit must expire "
                "on day 12 or later and must be unreserved.\n" + "\n".join(lines))
    return question, total


def process(rng):
    stock, backlog = rng.randint(6, 12), 0
    initial = stock
    lines = []
    for day in range(1, 7):
        arrivals, orders = rng.randint(3, 10), rng.randint(5, 12)
        cap = rng.randint(4, 10)
        lines.append(f"Day {day}: arrivals {arrivals}, new orders {orders}, shipping cap {cap}.")
        stock += arrivals
        backlog += orders
        shipped = min(stock, backlog, cap)
        stock -= shipped
        backlog -= shipped
    question = (f"Initially stock is {initial} and backlog is 0. Each day, add arrivals to stock "
                "and new orders to backlog. Then ship the minimum of stock, backlog, and that day's "
                "shipping cap. Decrement both stock and backlog by the amount shipped. "
                "What is the backlog at the end of day 6?\n" + "\n".join(lines))
    return question, backlog


def graph(rng):
    lines, total = [], 0
    relay_hold = rng.choice("JKL")
    for n in range(6):
        weight = rng.randint(3, 15)
        via = "".join(sorted(rng.sample(list("JKLM"), rng.randint(1, 3))))
        on_hold = rng.random() < 0.25
        lines.append(f"Order O{n}: units {weight}, relays {via}, hold {'yes' if on_hold else 'no'}.")
        if not on_hold and any(relay in via for relay in "JKL" if relay != relay_hold):
            total += weight
    question = (f"Relays J, K and L reach depot A. Relay M only reaches depot B. Relay {relay_hold} is "
                "down. Sum the units in distinct orders that are not on hold and can reach depot A "
                "via at least one of their listed relays that's up. Each letter is a separate relay.\n"
                + "\n".join(lines))
    return question, total


def stock_dense(rng, level):
    cutoff = rng.randint(8, 15)
    closed = rng.choice("XYZ")
    lines, total = [], 0
    for lot in range(9 + 3 * level):
        site = rng.choice("XYZ")
        sku = rng.choice(("Helia", "Helia", "Ocra"))
        expiry = cutoff + rng.choice((-2, -1, 0, 0, 1, 3))
        units = rng.randint(10, 30)
        confirmed = rng.randrange(1, units // 2)
        pending = rng.randrange(1, units // 2)
        status = rng.choice(("ready", "ready", "quarantine"))
        lines.append(f"L{lot+1:02d} {site} {sku} {expiry} {units} {confirmed} {pending} {status}")
        if site != closed and sku == "Helia" and expiry >= cutoff and status == "ready":
            total += units - confirmed
    question = (f"Compute the available quantity of Helia. Site {closed} is closed. Eligible lots are "
                f"at an open site, have status ready, and expire on day {cutoff} or later. Each listed lot "
                "is unique. Subtract confirmed reservations from each eligible lot's units. Pending reservations "
                "are provisional and do not reduce availability.\n"
                "Columns: lot site sku expiry units confirmed pending status\n" + "\n".join(lines))
    return question, total


def process_dense(rng, level):
    initial = rng.randint(4, 12)
    stock, rush, standard = initial, 0, 0
    lines = []
    for day in range(1, 6 + 2 * level):
        arrivals, new_rush, new_standard, cap = (rng.randint(2, 15), rng.randint(0, 7),
                                                rng.randint(3, 10), rng.randint(6, 14))
        lines.append(f"{day} {arrivals} {new_rush} {new_standard} {cap}")
        stock += arrivals
        rush += new_rush
        standard += new_standard
        capacity = min(stock, cap)
        sent_rush = min(rush, capacity)
        sent_standard = min(standard, capacity - sent_rush)
        rush -= sent_rush
        standard -= sent_standard
        stock -= sent_rush + sent_standard
    question = (f"The warehouse starts with stock {initial} and no backlog. Each day, add that day's arrivals "
                "to stock and its new orders to the corresponding backlogs. Ship up to the smaller of stock and "
                "the day's cap, clearing rush units first and then standard units. Decrement stock and the relevant "
                "backlogs by shipments. Unused stock and unshipped orders carry forward separately. "
                "What is the standard backlog at the end of the last day?\n"
                "Columns: day arrivals new_rush new_standard shipping_cap\n" + "\n".join(lines))
    return question, standard


def graph_dense(rng, level):
    nodes = "ABCDEFGHI"[:7 + level]
    closed = rng.choice(nodes[1:4])
    hops = 2 if level == 0 else 3
    threshold = rng.randint(2, 4)
    links = [(a, b, rng.randint(1, 6)) for i, a in enumerate(nodes) for b in nodes[i + 1:]
             if rng.random() < 0.4 or (a == "A" and b in "BC")]
    reached = {"A"}
    for _ in range(hops):
        reached |= {b for a, b, cap in links if cap >= threshold and a in reached and b != closed} | {
            a for a, b, cap in links if cap >= threshold and b in reached and a != closed
        }
    orders = [(rng.choice(nodes[1:]), rng.randint(2, 20), rng.random() < 0.25)
              for _ in range(8 + 2 * level)]
    total = sum(units for destination, units, hold in orders if destination in reached and not hold)
    link_lines = "\n".join(f"{a}-{b} {cap}" for a, b, cap in links)
    order_lines = "\n".join(f"O{i+1:02d} {node} {units} {'hold' if hold else 'ready'}"
                            for i, (node, units, hold) in enumerate(orders))
    question = (f"Start at depot A. Links are undirected. Hub {closed} is closed; discard every link touching it. "
                f"Use only links with capacity at least {threshold}. A destination is reachable with at most {hops} "
                "links in one valid path. Capacity is a per-link eligibility threshold. Sum units of ready orders at "
                "reachable destinations. Every order ID is unique, and each eligible order is counted once.\n"
                f"Links (endpoints capacity):\n{link_lines}\nOrders (id destination units status):\n{order_lines}")
    return question, total


def cases(split, count, suite="classic"):
    generators = (("stock", stock_dense), ("process", process_dense), ("graph", graph_dense)) if suite == "dense" \
        else (("stock", stock), ("process", process), ("graph", graph))
    for index in range(count):
        for family, generate in generators:
            if suite == "dense":
                rng = random.Random(f"qwen-swarm-dense-v1/{split}/{index}/{family}")
                question, expected = generate(rng, index % 3)
                yield f"dense-{split}-{family}-{index + 1:02d}", family, question, expected
                continue
            rng = random.Random(f"qwen-swarm-v1/{split}/{index}/{family}")
            question, answer = generate(rng)
            # Nearby distractors make off-by-one and double-counting errors consequential.
            wrong = set()
            while len(wrong) < 3:
                value = max(0, answer + rng.choice([-13, -9, -5, -2, -1, 1, 2, 5, 9, 13]))
                if value != answer:
                    wrong.add(value)
            choices = sorted(wrong | {answer})
            rng.shuffle(choices)
            options = "   ".join(f"{label}. {value}" for label, value in zip(LABELS, choices))
            yield (f"{split}-{family}-{index + 1:02d}", family, f"{question}\nOptions: {options}",
                   LABELS[choices.index(answer)])


def answer(text, numeric=False):
    last_line = text.strip().splitlines()[-1:] or [""]
    rule = r"FINAL: ([0-9]{1,9})" if numeric else r"FINAL: ([ABCD])"
    match = re.fullmatch(rule, last_line[0].strip())
    if numeric and match:
        return int(match[1])
    return match[1] if match else None


def vote(results):
    counts = Counter(result for result in results if result is not None)
    return next((label for label, count in counts.items() if count > len(results) / 2), None)


def budgets(total, size):
    share, remainder = divmod(total, size)
    return [share] * (size - remainder) + [share + 1] * remainder


def request_json(url, payload, api_key, timeout):
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    data = json.dumps(payload).encode() if payload is not None else None
    with urlopen(Request(url, data=data, headers=headers), timeout=timeout) as response:
        return json.load(response)


SAMPLING_OPTIONS = {"top_p": float, "top_k": int, "min_p": float, "presence_penalty": float,
                    "repetition_penalty": float}
LOGPROB_TAIL = 48
REASONING_END = "</think>"
END_TOKENS = {"<|im_end|>", "<|endoftext|>"}


def logprob_stats(tokens):
    if not tokens:
        return None
    values = [t["logprob"] for t in tokens]
    margins = [t["top_logprobs"][0]["logprob"] - t["top_logprobs"][1]["logprob"]
               for t in tokens if len(t.get("top_logprobs") or ()) > 1]
    return {
        "tokens": len(values), "sum": round(sum(values), 4), "mean": round(sum(values) / len(values), 4),
        "min": round(min(values), 4), "below_log_half": sum(v < -0.6931 for v in values),
        "mean_top2_margin": round(sum(margins) / len(margins), 4) if margins else None,
    }


def logprob_summary(logprobs, reasoning=None, tail=LOGPROB_TAIL):
    # vLLM returns logprobs for every generated token, thinking included: reasoning tokens, then
    # "</think>", then the answer, then an end token. Summarise both parts separately and keep the
    # answer tail in detail, where FINAL and CALL directives are written. Full per-token lists would
    # dominate the traces.
    tokens = (logprobs or {}).get("content") or []
    if not tokens:
        return None
    marker = next((i for i, t in enumerate(tokens) if t["token"] == REASONING_END), None)
    if marker is not None:
        thought, answer = tokens[:marker], tokens[marker + 1:]
    elif reasoning:
        thought, answer = tokens, []  # truncated before the end of the reasoning
    else:
        thought, answer = [], tokens  # thinking disabled
    answer = [t for t in answer if t["token"] not in END_TOKENS]
    return {
        "reasoning": logprob_stats(thought), "answer": logprob_stats(answer),
        "answer_tail": [[t["token"], round(t["logprob"], 4),
                         [[alt["token"], round(alt["logprob"], 4)] for alt in (t.get("top_logprobs") or ())[1:]]]
                        for t in answer[-tail:]],
    }


class Qwen:
    def __init__(self, args):
        self.args = args
        self.key = os.environ.get("QWEN_SWARM_API_KEY")

    def complete(self, messages, cap, seed):
        started_at, started = time(), perf_counter()
        payload = {
            "model": self.args.model, "messages": messages, "max_tokens": cap,
            "temperature": self.args.temperature, "seed": seed, "stream": False,
            "chat_template_kwargs": {"enable_thinking": self.args.thinking},
        }
        # Unset sampling options fall back to the server, which applies the model's generation_config.
        payload |= {name: getattr(self.args, name) for name in SAMPLING_OPTIONS
                    if getattr(self.args, name, None) is not None}
        top = getattr(self.args, "logprobs", 0) or 0
        if top:
            payload |= {"logprobs": True, "top_logprobs": top}
        response = request_json(f"{self.args.url}/chat/completions", payload, self.key, self.args.timeout)
        choice, usage = response["choices"][0], response["usage"]
        if response["model"] != self.args.model:
            raise ValueError(f"Unexpected response model: {response['model']}")
        if not 0 <= usage["completion_tokens"] <= cap:
            raise ValueError("Backend exceeded the per-call generation cap")
        message = choice.get("message") or {}
        # vLLM reasoning parsers expose the thinking text separately from the answer.
        reasoning = message.get("reasoning_content")
        if reasoning is None:
            reasoning = message.get("reasoning")
        metrics = {
            "input_tokens": usage["prompt_tokens"], "output_tokens": usage["completion_tokens"],
            "cached_input_tokens": (usage.get("prompt_tokens_details") or {}).get("cached_tokens"),
            "reasoning_tokens": (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            "finish": choice["finish_reason"], "model_ms": round(1000 * (perf_counter() - started)),
            "started_at": round(started_at, 3), "request_seed": seed,
            "prompt_sha256": sha256(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode()).hexdigest(),
            "prompt_chars": sum(len(m.get("content") or "") for m in messages),
            "response_id": response.get("id"), "system_fingerprint": response.get("system_fingerprint"),
            "reasoning": reasoning,
        }
        if top:
            metrics["logprobs"] = logprob_summary(choice.get("logprobs"), reasoning)
        return response, metrics

    def __call__(self, prompt, cap, seed):
        response, metrics = self.complete([
            {"role": "system", "content": SYSTEM}, {"role": "user", "content": prompt},
        ], cap, seed)
        return response["choices"][0]["message"]["content"] or "", metrics


@contextmanager
def hermes_runtime(qwen):
    # Isolate all Hermes profiles, sessions and caches from the deployed service.
    with TemporaryDirectory(prefix="qwen-swarm-") as home:
        previous_home = os.environ.get("HERMES_HOME")
        os.environ["HERMES_HOME"] = home
        try:
            from run_agent import AIAgent
            with hermes_proxy(qwen, AIAgent) as complete:
                yield complete
        finally:
            if previous_home is None:
                os.environ.pop("HERMES_HOME")
            else:
                os.environ["HERMES_HOME"] = previous_home


@contextmanager
def hermes_proxy(qwen, agent_class):
    # Meter actual vLLM requests, including any repeated attempts by Hermes.
    pending = {}
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            token = self.headers.get("Authorization", "").removeprefix("Bearer ")
            with lock:
                call = pending.get(token)
                if call is None or self.path != "/v1/chat/completions":
                    self.send_error(404)
                    return
                call["attempts"] += 1
                if call["attempts"] != 1:
                    self.send_error(400, "One request allowed per benchmark step")
                    return
            try:
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                if payload.get("tools") or payload.get("stream") or payload["model"] != qwen.args.model:
                    raise ValueError(f"Unexpected Hermes request: tools={bool(payload.get('tools'))}, "
                                     f"stream={bool(payload.get('stream'))}, model={payload['model']}")
                response, call["metrics"] = qwen.complete(payload["messages"], call["cap"], call["seed"])
                # Hermes normally continues truncated replies. Preserve the real vLLM
                # finish reason in the trace and return the capped text in this turn.
                if call["metrics"]["finish"] == "length":
                    response["choices"][0]["finish_reason"] = "stop"
                data = json.dumps(response).encode()
            except Exception as exc:
                call["error"] = error_label(exc)
                self.send_error(400, "Upstream request failed")
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    def complete(prompt, cap, seed):
        token = f"swarm-{uuid4().hex}"
        call = {"cap": cap, "seed": seed, "attempts": 0}
        with lock:
            pending[token] = call
        try:
            agent = agent_class(
                base_url=f"http://127.0.0.1:{server.server_port}/v1", api_key=token,
                provider="custom", api_mode="chat_completions", model=qwen.args.model,
                max_iterations=1, max_tokens=cap, enabled_toolsets=[], quiet_mode=True,
                skip_context_files=True, skip_memory=True, load_soul_identity=False,
            )
            # The deployed Hermes version defaults to streaming even in quiet mode.
            # Use the same non-streaming vLLM protocol as the direct arm.
            agent._disable_streaming = True
            try:
                result = agent.run_conversation(prompt, system_message=SYSTEM)
            finally:
                agent.release_clients()
            if call["attempts"] != 1 or "metrics" not in call:
                raise RuntimeError(f"Hermes requests={call['attempts']}; {call.get('error', 'no metered response')}")
            return result.get("final_response") or "", call["metrics"]
        finally:
            with lock:
                del pending[token]

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield complete
        finally:
            server.shutdown()
            thread.join()


def error_label(exc):
    status = getattr(exc, "code", None)
    detail = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else ""
    return " ".join(str(part) for part in (type(exc).__name__, status, detail[:200]) if part)


def solve(topology, question, complete, budget, seed, pool, numeric=False):
    caps = iter(enumerate(budgets(budget, CALLS[topology])))
    hint = "Show at most two short sentences of working. End with exactly one line: FINAL: <letter>."
    if numeric:
        hint = "Use compact working with intermediate totals. End with a line containing only FINAL: <integer>."
    trace = []

    def step(spec):
        index, cap, role, proposals = spec
        context = "\n\nPrevious proposals:\n" + "\n".join(proposals) if proposals else ""
        prompt = f"{role}\n{question}{context}\n\n{hint}"
        try:
            text, metrics = complete(prompt, cap, seed + index)
            # A capped generation can contain a valid answer before its last token.
            return {"role": role, "cap": cap, "seed": seed + index, "text": text, **metrics}
        except Exception as exc:
            return {"role": role, "cap": cap, "seed": seed + index, "text": "", "error": error_label(exc)}

    def run(roles, proposals=None):
        proposals = proposals or [()] * len(roles)
        jobs = [(*next(caps), role, notes) for role, notes in zip(roles, proposals)]
        result = [step(jobs[0])] if len(jobs) == 1 else list(pool.map(step, jobs))
        trace.extend(result)
        return [item["text"] for item in result]

    if topology == "single":
        return answer(run([ROLES[0]])[0], numeric), trace
    if topology == "sequential":
        draft = run([ROLES[0]])
        review = run(["Audit the previous proposal, correct its mistakes and give your own answer."], [draft])
        final = run(["Resolve the draft and the review against the original data. Give the final answer."],
                    [draft + review])
        return answer(final[0], numeric), trace

    roles = [ROLES[0]] * 3 if topology == "independent" else ROLES
    proposals = run(roles)
    if topology in ("decentralized", "hybrid"):
        initial = proposals
        proposals = run(["Reassess your answer using both peers' proposals. Give your own final answer."] * 3,
                        [initial[i:] + initial[:i] for i in range(3)])
    if topology in ("centralized", "hybrid"):
        result = run(["Verify the specialists' proposals against the source facts and decide the final answer."],
                     [proposals])
        return answer(result[0], numeric), trace
    return vote([answer(text, numeric) for text in proposals]), trace


def summary(rows):
    won = sum(row["correct"] for row in rows)
    times = [row["ms"] for row in rows]
    metered = [row for row in rows if row["input_tokens"] is not None]
    tokens = sum(row["input_tokens"] + row["output_tokens"] for row in metered)
    return {"correct": won, "n": len(rows), "errors": sum(row["error"] for row in rows),
            "no_answer": sum(row["answer"] is None for row in rows),
            "truncated_calls": sum(step.get("finish") == "length" for row in rows for step in row["steps"]),
            "p50_ms": round(median(times)), "p95_ms": round(quantiles(times, n=20, method="inclusive")[-1])
            if len(times) > 1 else times[0], "metered": len(metered),
            "input_tokens": sum(row["input_tokens"] for row in metered),
            "output_tokens": sum(row["output_tokens"] for row in metered),
            "success_per_1k_tokens": round(1000 * sum(row["correct"] for row in metered) / tokens, 3)
            if tokens else None}


def paired_results(rows, baseline, cluster="case"):
    if not baseline:
        return None
    truth = {(row["case"], row["repetition"]): row["correct"] for row in baseline}
    by_case = {}
    by_family = {}
    cluster_families = {}
    for row in rows:
        key = (row["case"], row["repetition"])
        group = row[cluster]
        family = cluster_families.setdefault(group, row["family"])
        by_family.setdefault(family, set()).add(group)
        by_case.setdefault(group, []).append(int(row["correct"]) - int(truth[key]))
    changes = [change for group in by_case.values() for change in group]
    rng = random.Random(2047)
    strata = [[(sum(by_case[case]), len(by_case[case])) for case in sorted(group)] for group in by_family.values()]
    boot = []
    for _ in range(2000):
        samples = [sample for stratum in strata for sample in rng.choices(stratum, k=len(stratum))]
        size = len(changes) if cluster == "case" else sum(count for _, count in samples)
        boot.append(100 * sum(change for change, _ in samples) / size)
    interval = quantiles(boot, n=40, method="inclusive")
    return {"wins": changes.count(1), "losses": changes.count(-1), "pairs": len(changes),
            "delta_pp": round(100 * sum(changes) / len(changes), 2),
            "bootstrap_95_pp": [round(interval[0], 2), round(interval[-1], 2)]}


def benchmark(args, emit, runtimes):
    suite = list(cases(args.split, args.cases_per_family, args.suite))
    digest = sha256(json.dumps(suite, ensure_ascii=True).encode()).hexdigest()
    emit({"type": "run", "model": args.model, "thinking": args.thinking,
          "temperature": args.temperature, "budget": args.budget, "seed": args.seed,
          "cases_sha256": digest, "repeats": args.repeats, "split": args.split, "suite": args.suite,
          "cases_per_family": args.cases_per_family, "parallel_calls": args.parallel,
          "runtimes": list(runtimes), "topologies": args.topologies})
    for runtime, complete in runtimes.items():
        try:
            _, metrics = complete("Reply with FINAL: A.", 128, args.seed)
        except Exception as exc:
            emit({"type": "warmup", "runtime": runtime, "error": error_label(exc)})
            return 1
        emit({"type": "warmup", "runtime": runtime, **metrics})
    rows = []
    conditions = [(runtime, topology) for runtime in runtimes for topology in args.topologies]
    with ThreadPoolExecutor(max_workers=args.parallel) as pool:
        for repetition in range(args.repeats):
            seed = args.seed + 1009 * repetition
            for case_id, family, question, expected in suite:
                ordered = conditions.copy()
                random.Random(f"{seed}/{case_id}").shuffle(ordered)
                for runtime, topology in ordered:
                    started = perf_counter()
                    got, trace = solve(topology, question, runtimes[runtime], args.budget, seed, pool,
                                       numeric=args.suite == "dense")
                    failed = any("error" in step for step in trace)
                    row = {"type": "trial", "case": case_id, "family": family, "expected": expected,
                           "answer": got, "correct": got == expected and not failed, "error": failed,
                           "runtime": runtime, "topology": topology, "repetition": repetition,
                           "ms": round(1000 * (perf_counter() - started)), "calls": len(trace),
                           "input_tokens": None if failed else sum(step["input_tokens"] for step in trace),
                           "output_tokens": None if failed else sum(step["output_tokens"] for step in trace),
                           "steps": trace}
                    rows.append(row)
                    emit(row)
    only = {(runtime, topology): [r for r in rows if (r["runtime"], r["topology"]) == (runtime, topology)]
            for runtime, topology in conditions}
    for (runtime, topology), selection in only.items():
        baseline = only.get((runtime, "single"), [])
        pairs = paired_results(selection, baseline)
        direct = only.get(("direct", topology)) if runtime == "hermes" else None
        emit({"type": "summary", "runtime": runtime, "topology": topology, **summary(selection),
              "wins_vs_single": pairs["wins"] if pairs else None, "losses_vs_single": pairs["losses"] if pairs else None,
              "vs_single": pairs, "vs_direct": paired_results(selection, direct),
              "families": {name: {**summary([r for r in selection if r["family"] == name]),
                                  "vs_single": paired_results([r for r in selection if r["family"] == name], baseline)}
                           for name in ("stock", "process", "graph")}})
    return int(any(row["error"] for row in rows))


def arguments():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default=URL)
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--runtime", choices=("direct", "hermes", "both"), default="direct")
    parser.add_argument("--topologies", nargs="+", choices=tuple(CALLS), default=list(CALLS))
    parser.add_argument("--budget", type=int, default=2240)
    parser.add_argument("--thinking", action=argparse.BooleanOptionalAction, default=False)
    parser.add_argument("--temperature", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--cases-per-family", type=int, default=2)
    parser.add_argument("--suite", choices=("classic", "dense"), default="classic")
    parser.add_argument("--split", choices=("pilot", "holdout"), default="pilot")
    parser.add_argument("--parallel", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=45)
    parser.add_argument("--list-cases", action="store_true")
    args = parser.parse_args()
    if min(args.parallel, args.repeats, args.cases_per_family, args.timeout) < 1:
        parser.error("parallelism, repeats, cases per family and timeout must be positive")
    if args.budget < max(CALLS[mode] for mode in args.topologies):
        parser.error("generation budget must allot at least one token to each planned call")
    if len(set(args.topologies)) != len(args.topologies) or not 0 <= args.temperature <= 2:
        parser.error("topologies must be unique and temperature must be within [0, 2]")
    args.url = args.url.rstrip("/")
    return args


def main():
    args = arguments()
    output = sys.stdout

    def emit(row):
        print(json.dumps(row, ensure_ascii=True), file=output, flush=True)

    if args.list_cases:
        for case_id, family, question, expected in cases(args.split, args.cases_per_family, args.suite):
            emit({"case": case_id, "family": family, "question": question, "expected": expected})
        return 0
    qwen = Qwen(args)
    advertised = request_json(f"{args.url}/models", None, qwen.key, args.timeout)["data"]
    model = next((entry for entry in advertised if entry["id"] == args.model), None)
    if model is None:
        raise SystemExit(f"Configured model {args.model} was not advertised by {args.url}/models")
    emit({"type": "model", "id": model["id"], "root": model.get("root"),
          "max_model_len": model.get("max_model_len")})
    if args.runtime == "direct":
        return benchmark(args, emit, {"direct": qwen})
    with redirect_stdout(sys.stderr), hermes_runtime(qwen) as hermes:
        runtimes = {"direct": qwen, "hermes": hermes} if args.runtime == "both" else {"hermes": hermes}
        return benchmark(args, emit, runtimes)


if __name__ == "__main__":
    sys.exit(main())
