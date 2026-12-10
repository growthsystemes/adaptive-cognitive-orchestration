#!/bin/sh
# Run every condition of a campaign as SHARDS parallel research.py processes, then merge and report.
#
#   RUN=/runs/name URL=http://host:8000/v1 SHARDS=8 COMMON="workbench --cache ..." \
#     sh scripts/run_campaign.sh conditions.txt
#
# conditions.txt: one condition per line, "NAME extra research.py options"; '#' starts a comment.
# Restartable: a shard without its .done marker is resumed from its partial trace.
set -eu
: "${RUN:?}" "${URL:?}" "${SHARDS:?}" "${COMMON:?}"
CONDITIONS=$1
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
mkdir -p "$RUN"
rm -f "$RUN/stop"
python -B "$HERE/preflight_endpoint.py" --url "$URL" > "$RUN/preflight.json" 2> "$RUN/preflight.log" || {
  cat "$RUN/preflight.log"; exit 2; }
python -B "$HERE/sample_server_metrics.py" --url "$URL" --every 15 --stop-file "$RUN/stop" \
  --out "$RUN/server-metrics.jsonl" &
SAMPLER=$!

pids=""
while read -r name options; do
  case "$name" in ''|\#*) continue ;; esac
  mkdir -p "$RUN/$name"
  i=0
  while [ "$i" -lt "$SHARDS" ]; do
    shard="$RUN/$name/shard-$i"
    if [ ! -e "$shard.done" ]; then
      resume=""
      if [ -s "$shard.jsonl" ]; then
        partial="$shard.partial-$(date +%s).jsonl"
        mv "$shard.jsonl" "$partial"
        resume="--resume $partial"
      fi
      # shellcheck disable=SC2086 # options are word lists by design
      (cd "$ROOT/benchmarks/qwen_swarm" && python -B -u research.py $COMMON $options --url "$URL" \
        --shard "$i/$SHARDS" --out "$shard.jsonl" $resume > "$shard.log" 2>&1 && touch "$shard.done") &
      pids="$pids $!"
    fi
    i=$((i + 1))
  done
done < "$CONDITIONS"

status=0
for pid in $pids; do wait "$pid" || status=1; done
touch "$RUN/stop"
wait "$SAMPLER" || true

while read -r name options; do
  case "$name" in ''|\#*) continue ;; esac
  if [ "$(ls "$RUN/$name"/shard-*.done 2>/dev/null | wc -l)" -eq "$SHARDS" ] && [ ! -s "$RUN/$name.jsonl" ]; then
    python -B "$HERE/merge_shards.py" "$RUN/$name.jsonl" $(ls "$RUN/$name"/shard-*.jsonl | grep -v partial)
  fi
done < "$CONDITIONS"
python -B "$HERE/pilot_report.py" "$RUN" > "$RUN/report.json" || status=1
exit $status
