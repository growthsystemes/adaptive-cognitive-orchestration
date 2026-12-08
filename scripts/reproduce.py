#!/usr/bin/env python3
"""Fetch and verify the frozen selection, then optionally run inference."""

import argparse
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "datasets/2026-12-08.json"
RUNNER = ROOT / "benchmarks/qwen_swarm/research.py"
WORKBENCH_DEPENDENCIES = ROOT / "requirements-workbench.txt"


def require_workbench_dependencies():
    for requirement in WORKBENCH_DEPENDENCIES.read_text(encoding="utf-8").splitlines():
        package, pinned = requirement.split("==")
        try:
            actual = version(package)
        except PackageNotFoundError:
            actual = "missing"
        if actual != pinned:
            raise ValueError(f"{package}: found {actual}, expected {pinned}. Install requirements-workbench.txt.")


def main():
    plan = json.loads(PLAN.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", choices=tuple(plan["manifests"]))
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache")
    parser.add_argument("--url", help="OpenAI-compatible /v1 endpoint. Omit for data verification only.")
    parser.add_argument("--out", type=Path, help="New JSONL trace file for an inference run.")
    parser.add_argument("--resume", type=Path, help="Reuse completed trials from a prior trace.")
    args = parser.parse_args()
    if bool(args.url) != bool(args.out) or (args.resume and not args.out):
        parser.error("--url and --out are required together, and --resume requires both")
    if args.out and args.out.exists():
        parser.error("Choose a new --out path")
    if args.url and args.dataset == "workbench":
        require_workbench_dependencies()

    runner = [sys.executable, "-B", str(RUNNER), args.dataset, "--cache", str(args.cache)]
    subprocess.run([*runner, "--fetch"], check=True)
    config = [*runner, *plan["commands"][args.dataset]]
    actual = json.loads(subprocess.check_output([*config, "--plan"], text=True, encoding="utf-8"))
    expected = plan["manifests"][args.dataset]
    # The original code digests preserve run provenance. The published runner uses a portable transport.
    checked = (expected.keys() | actual.keys()) - {"code", "url"}
    changed = sorted(key for key in checked if expected.get(key) != actual.get(key))
    if changed:
        raise ValueError(f"Frozen manifest mismatch for {args.dataset}: {', '.join(changed)}")
    print(f"Verified {args.dataset}: {actual['cases']} cases, {actual['groups']} groups, {actual['trials']} trials.",
          flush=True)
    if args.url:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        run = [*config, "--url", args.url, "--out", str(args.out)]
        if args.resume:
            run.extend(["--resume", str(args.resume)])
        return subprocess.run(run).returncode
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
