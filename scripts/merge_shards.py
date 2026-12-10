"""Join the shard traces of one run (research.py --shard I/N) into a single trace with its summaries.

    python3 scripts/merge_shards.py OUT.jsonl SHARD_0.jsonl SHARD_1.jsonl ...

Refuses shards of different runs, a missing or repeated shard, and a missing or duplicate trial.
"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "benchmarks" / "qwen_swarm"))
import research  # noqa: E402


def main(argv):
    if len(argv) < 3:
        print(__doc__, file=sys.stderr)
        return 2
    print(f"{research.merge_shards(argv[2:], argv[1])} trials merged into {argv[1]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
