"""Sample vLLM server metrics during a campaign, as JSON lines joinable on the calls' started_at.

The server does not report cached prompt tokens per call. Its prefix-cache counters, sampled over time,
give the share of prompt tokens served from cache during a window, and the running and waiting
requests show the load from every client of a shared server.

    python3 scripts/sample_server_metrics.py --url http://host:8000/v1 --every 30 --out metrics.jsonl
"""
import argparse
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

GAUGES = {
    "vllm:num_requests_running": "running", "vllm:num_requests_waiting": "waiting",
    "vllm:kv_cache_usage_perc": "kv_cache_usage", "vllm:prefix_cache_queries_total": "prefix_queries",
    "vllm:prefix_cache_hits_total": "prefix_hits", "vllm:num_preemptions_total": "preemptions",
    "vllm:prompt_tokens_total": "prompt_tokens", "vllm:generation_tokens_total": "generation_tokens",
}
LINE = re.compile(r"^([a-z_:]+)(?:\{[^}]*\})? ([0-9.eE+-]+)$")


def sample(url, model, timeout):
    with urlopen(url, timeout=timeout) as response:
        text = response.read().decode()
    values = {}
    for line in text.splitlines():
        match = LINE.match(line)
        if match and match[1] in GAUGES and (model is None or f'model_name="{model}"' in line):
            values[GAUGES[match[1]]] = values.get(GAUGES[match[1]], 0.0) + float(match[2])
    return values


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", required=True, help="OpenAI-compatible base URL ending in /v1")
    parser.add_argument("--model", default="Qwen/Qwen4-35B-A3B")
    parser.add_argument("--every", type=float, default=30.0)
    parser.add_argument("--until", type=float, help="Stop at this Unix time")
    parser.add_argument("--stop-file", help="Stop once this file exists")
    parser.add_argument("--out", required=True)
    args = parser.parse_args()
    base = args.url.rstrip("/")
    metrics_url = (base[:-3] if base.endswith("/v1") else base) + "/metrics"
    with open(args.out, "a", encoding="utf-8") as out:
        while args.until is None or time.time() < args.until:
            row = {"time": round(time.time(), 3)}
            try:
                row |= sample(metrics_url, args.model, 20)
            except (HTTPError, URLError, TimeoutError, OSError) as exc:
                row["error"] = f"{type(exc).__name__}: {exc}"[:200]
            print(json.dumps(row), file=out, flush=True)
            if args.stop_file and os.path.exists(args.stop_file):
                break
            time.sleep(args.every)
    return 0


if __name__ == "__main__":
    sys.exit(main())
