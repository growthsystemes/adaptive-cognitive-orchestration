"""Check what an OpenAI-compatible vLLM endpoint lets a trace record, before a campaign.

Each check prints a verdict. The run fails (exit 1) when a field the trace schema relies on is missing.
Standard library only, so it runs in the plain python:3.12-slim image of the campaign Jobs.

    python3 scripts/preflight_endpoint.py --url http://host:8000/v1 [--sweep 1 4 8 16] > preflight.json

The endpoint may serve other clients. Keep the sweep levels low unless the server is reserved.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

MODEL = "Qwen/Qwen4-35B-A3B"
QUESTION = [{"role": "user", "content": "A meeting starts at 14:30 and lasts 95 minutes. When does it end? "
             "Answer on the last line as FINAL: HH:MM."}]
METRICS = ("vllm:num_requests_running", "vllm:num_requests_waiting", "vllm:kv_cache_usage_perc",
           "vllm:gpu_cache_usage_perc", "vllm:prefix_cache_queries", "vllm:prefix_cache_hits",
           "vllm:cache_config_info", "vllm:num_preemptions")


class Endpoint:
    def __init__(self, url, model, key, timeout):
        self.url, self.model, self.key, self.timeout = url.rstrip("/"), model, key, timeout

    def request(self, path, payload=None, raw=False):
        headers = {"Content-Type": "application/json"}
        if self.key:
            headers["Authorization"] = f"Bearer {self.key}"
        data = json.dumps(payload).encode() if payload is not None else None
        started = time.perf_counter()
        try:
            with urlopen(Request(self.url + path, data=data, headers=headers), timeout=self.timeout) as response:
                body = response.read().decode()
        except (HTTPError, URLError, TimeoutError, OSError) as exc:
            return {"error": f"{type(exc).__name__}: {exc}"[:300]}, None
        return (body if raw else json.loads(body)), round(1000 * (time.perf_counter() - started))

    def chat(self, messages, thinking=True, **options):
        return self.request("/chat/completions", {
            "model": self.model, "messages": messages, "temperature": 0.2, "seed": 42, "stream": False,
            "chat_template_kwargs": {"enable_thinking": thinking}, **options})

    def server_metrics(self):
        # /metrics sits next to /v1 on vLLM.
        root = self.url[:-3] if self.url.endswith("/v1") else self.url
        saved, self.url = self.url, root
        try:
            body, _ = self.request("/metrics", raw=True)
        finally:
            self.url = saved
        if isinstance(body, dict):
            return body
        return [line for line in body.splitlines() if line.startswith(METRICS)]


def message(reply):
    choice = reply["choices"][0]
    msg = choice.get("message") or {}
    reasoning = msg.get("reasoning_content")
    return choice, msg.get("content") or "", reasoning if reasoning is not None else msg.get("reasoning")


def check(report, name, ok, **details):
    report["checks"].append({"check": name, "ok": ok, **details})
    print(json.dumps({"check": name, "ok": ok, **details}, ensure_ascii=True)[:600], file=sys.stderr)


def run(endpoint, sweep):
    report = {"url": endpoint.url, "model": endpoint.model, "checks": []}
    models, _ = endpoint.request("/models")
    served = {m["id"]: m for m in models.get("data", [])} if "error" not in models else {}
    check(report, "model_served", endpoint.model in served, error=models.get("error"),
          max_model_len=served.get(endpoint.model, {}).get("max_model_len"))
    if endpoint.model not in served:
        return report
    report["metrics_before"] = endpoint.server_metrics()

    reply, ms = endpoint.chat(QUESTION, max_tokens=2048, logprobs=True, top_logprobs=5)
    if "error" in reply:
        check(report, "chat_completion", False, error=reply["error"])
        return report
    choice, content, reasoning = message(reply)
    usage = reply["usage"]
    check(report, "reasoning_text_separated", bool(reasoning) and "<think>" not in content,
          reasoning_chars=len(reasoning or ""), content_chars=len(content), ms=ms,
          message_keys=sorted((choice.get("message") or {}).keys()))
    check(report, "reasoning_token_count", (usage.get("completion_tokens_details") or {}).get("reasoning_tokens") is not None,
          usage=usage, note="Without it, reasoning length is estimated from characters")
    tokens = len(((choice.get("logprobs") or {}).get("content")) or [])
    check(report, "logprobs_returned", tokens > 0, logprob_tokens=tokens,
          completion_tokens=usage["completion_tokens"],
          covers_reasoning=tokens == usage["completion_tokens"])
    check(report, "response_identity", bool(reply.get("id")), id=reply.get("id"),
          system_fingerprint=reply.get("system_fingerprint"))

    second, _ = endpoint.chat(QUESTION, max_tokens=2048)
    if "error" not in second:
        _, content2, reasoning2 = message(second)
        check(report, "same_seed_reproducible", content2 == content and reasoning2 == reasoning,
              same_content=content2 == content, same_reasoning=reasoning2 == reasoning,
              note="False is expected with batched inference; plan repeated runs instead of relying on seeds")

    truncated, _ = endpoint.chat(QUESTION, max_tokens=48)
    if "error" not in truncated:
        choice, content, reasoning = message(truncated)
        check(report, "truncation_visible", choice["finish_reason"] == "length",
              finish=choice["finish_reason"], content_chars=len(content), reasoning_chars=len(reasoning or ""),
              note="Content is usually empty when the cap falls inside the reasoning")

    plain, _ = endpoint.chat(QUESTION, thinking=False, max_tokens=256)
    if "error" not in plain:
        _, content, reasoning = message(plain)
        check(report, "thinking_can_be_disabled", not reasoning and bool(content), content_chars=len(content))

    filler = " ".join(f"tool_{i}(arg_{i}: str) returns record {i} of the synthetic workspace." for i in range(600))
    long_prompt = [{"role": "user", "content": filler + "\nReply with FINAL: OK"}]
    first, first_ms = endpoint.chat(long_prompt, thinking=False, max_tokens=16)
    again, again_ms = endpoint.chat(long_prompt, thinking=False, max_tokens=16)
    if "error" not in first and "error" not in again:
        cached = (again["usage"].get("prompt_tokens_details") or {}).get("cached_tokens")
        check(report, "cached_tokens_reported", cached is not None, cached_tokens=cached,
              prompt_tokens=again["usage"]["prompt_tokens"], first_ms=first_ms, second_ms=again_ms,
              note="Needs vLLM --enable-prompt-tokens-details; latency drop alone hints at prefix caching")

    fixed, _ = endpoint.chat(QUESTION, thinking=False, max_tokens=64, min_tokens=64, ignore_eos=True)
    check(report, "fixed_length_generation", "error" not in fixed
          and fixed["usage"]["completion_tokens"] == 64, error=fixed.get("error"))

    report["metrics_mid"] = endpoint.server_metrics()
    if sweep:
        report["sweep"] = throughput(endpoint, sweep)
        report["metrics_after"] = endpoint.server_metrics()
    return report


def throughput(endpoint, levels):
    # WorkBench-shaped load: a long shared prefix, a unique suffix and a fixed output length.
    prefix = " ".join(f"Tool {i}: calendar.search_events(query: str, time_min: str) returns at most five events."
                      for i in range(420))

    def one(index, level):
        reply, ms = endpoint.chat([{"role": "user", "content": f"{prefix}\nTask {level}-{index}: summarise."}],
                                  thinking=False, max_tokens=256, min_tokens=256, ignore_eos=True)
        if "error" in reply:
            return {"error": reply["error"]}
        usage = reply["usage"]
        return {"ms": ms, "output": usage["completion_tokens"], "input": usage["prompt_tokens"]}

    rows = []
    for level in levels:
        started = time.perf_counter()
        with ThreadPoolExecutor(level) as pool:
            results = list(pool.map(lambda i, level=level: one(i, level), range(level)))
        wall = time.perf_counter() - started
        done = [r for r in results if "error" not in r]
        latencies = sorted(r["ms"] for r in done)
        rows.append({"concurrency": level, "ok": len(done), "errors": len(results) - len(done),
                     "wall_s": round(wall, 1), "output_tokens_per_s": round(sum(r["output"] for r in done) / wall, 1),
                     "p50_ms": latencies[len(latencies) // 2] if latencies else None,
                     "max_ms": latencies[-1] if latencies else None,
                     "input_tokens": done[0]["input"] if done else None})
        print(json.dumps({"sweep": rows[-1]}), file=sys.stderr)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help="OpenAI-compatible base URL ending in /v1")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--sweep", type=int, nargs="*", default=[], help="Concurrency levels to measure")
    args = parser.parse_args()
    if any(level < 1 or level > 64 for level in args.sweep):
        parser.error("Sweep levels must be between 1 and 64")
    report = run(Endpoint(args.url, args.model, os.environ.get("QWEN_SWARM_API_KEY"), args.timeout), args.sweep)
    print(json.dumps(report, ensure_ascii=True, indent=1))
    required = {"model_served", "chat_completion", "reasoning_text_separated", "truncation_visible"}
    failed = [c["check"] for c in report["checks"] if c["check"] in required and not c["ok"]]
    return 1 if failed or not report["checks"] else 0


if __name__ == "__main__":
    sys.exit(main())
