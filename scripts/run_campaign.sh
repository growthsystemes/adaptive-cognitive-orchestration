#!/bin/sh
# Run every condition of a campaign as SHARDS parallel research.py processes, then merge and report.
#
#   RUN=/runs/name URL=http://host:8000/v1 SHARDS=8 COMMON="workbench --cache ..." \
#     sh scripts/run_campaign.sh conditions.txt
#
# conditions.txt: one condition per line, "NAME [shards=N] extra research.py options"; '#' starts a comment.
# shards=N overrides SHARDS for that condition (an ensemble process sends three requests at once).
# Restartable: a shard without its .done marker is resumed from its partial trace.
set -eu
: "${RUN:?}" "${URL:?}" "${SHARDS:?}" "${COMMON:?}"
CONDITIONS=$1
HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(dirname "$HERE")
# Sets n (shard count) and strips a leading shards=N from options.
shards_of() {
  n=$SHARDS
  case "$options" in
    shards=*)
      n=${options%% *}; n=${n#shards=}; options=${options#"shards=$n"}
      case "$n" in ''|*[!0-9]*|0) echo "bad shards=$n" >&2; exit 2 ;; esac ;;
  esac
}

# Check every shard count before starting anything.
while read -r name options; do
  case "$name" in ''|\#*) continue ;; esac
  shards_of
done < "$CONDITIONS"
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
  shards_of
  mkdir -p "$RUN/$name"
  i=0
  while [ "$i" -lt "$n" ]; do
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
        --shard "$i/$n" --out "$shard.jsonl" $resume > "$shard.log" 2>&1 && touch "$shard.done") &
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
  shards_of
  if [ "$(ls "$RUN/$name"/shard-*.done 2>/dev/null | wc -l)" -eq "$n" ] && [ ! -s "$RUN/$name.jsonl" ]; then
    python -B "$HERE/merge_shards.py" "$RUN/$name.jsonl" $(ls "$RUN/$name"/shard-*.jsonl | grep -v partial)
  fi
done < "$CONDITIONS"
python -B "$HERE/pilot_report.py" "$RUN" > "$RUN/report.json" || status=1
exit $status
