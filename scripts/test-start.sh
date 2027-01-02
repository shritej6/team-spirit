#!/usr/bin/env bash
# From how slow a start do copies of a ready machine beat starting again? The
# same program and cases, both ways on this one server: as copies of one Virtax
# machine, and as plain processes, the cheapest way to start again. Both must
# give the same answer in every case. Prints one JSON line for each start.
# usage: test-start.sh PATH_TO_QPU_KO DIRECTORY FUTURES PARALLEL START_SECONDS...
# COPIES_LAST=1 runs the restarts first. Needs Docker, and a cluster with our monitor.
set -euo pipefail
[ $# -ge 5 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=${1:?driver}; RESULTS=${2:?directory}; FUTURES=${3:?futures}; PARALLEL=${4:?parallel}; shift 4
mkdir -p "$RESULTS"
TOOLS=$(mktemp -d); trap 'rm -rf "$TOOLS"' EXIT
# The same BusyBox that the machine has, so that both do the same work.
BOX=$(docker create "$BUSYBOX")
docker cp -q "$BOX:/bin/busybox" "$TOOLS/busybox"; docker rm "$BOX" >/dev/null
export PATH="$TOOLS:$PATH"
python3 -c 'import json, sys; n = int(sys.argv[1]); print(json.dumps({"case": {"one_of": [f"1/{n}"] * n}}))' "$FUTURES" >"$RESULTS/models.json"

alone() { # ROUNDS: seconds that one start takes here, the middle of five
  for _ in 1 2 3 4 5; do
    local began; began=$(date +%s%N)
    busybox sh demo/start/program.sh "$1" 0 >/dev/null
    echo $(($(date +%s%N) - began))
  done | sort -n | awk 'NR == 3 { printf "%.3f", $1 / 1e9 }'
}
copies() { # ROUNDS NAME: with the start of the machine, which the copies share
  local machine; machine=$(scripts/start-machine.sh "start-$$-$2" "$MODULE" demo/start/program.sh "$1")
  scripts/explore.sh "$machine" "$RESULTS" "$2" --models "$RESULTS/models.json" --worlds "$FUTURES" --parallel "$PARALLEL" --world-seconds 60
}
restarts() { # ROUNDS NAME: as many at once as there are processors
  seq 0 $((FUTURES - 1)) | xargs -P "$(nproc)" -I{} busybox sh demo/start/program.sh "$1" {} >"$RESULTS/$2.restarts"
}
export -f copies restarts
export MODULE RESULTS FUTURES PARALLEL

# How long 2,000,000 rounds of work take here. From that, the rounds for each start.
RATE=$(alone 2000000)
for START in "$@"; do
  ROUNDS=$(awk -v s="$START" -v r="$RATE" 'BEGIN { printf "%d", s * 2000000 / r }')
  NAME=start-$START
  for WAY in $([ -n "${COPIES_LAST:-}" ] && echo restarts copies || echo copies restarts); do
    scripts/cpu-seconds.sh "$RESULTS/$NAME-$WAY.cost" bash -euo pipefail -c "$WAY \"\$@\"" x "$ROUNDS" "$NAME" >&2
  done
  jq -r 'select(.state == "passed" or .state == "failed") | "\(.answer) \(if .state == "passed" then 1 else 0 end)"' \
    "$RESULTS/$NAME.worlds" | sort >"$RESULTS/$NAME.copied"
  sort "$RESULTS/$NAME.restarts" | cmp - "$RESULTS/$NAME.copied" >&2 ||
    { echo "FAIL: the two ways do not give the same answers" >&2; exit 1; }
  [ "$(wc -l <"$RESULTS/$NAME.copied")" = "$FUTURES" ] || { echo "FAIL: not every case has an answer" >&2; exit 1; }
  jq -nc --argjson rounds "$ROUNDS" --argjson futures "$FUTURES" --argjson at_once "$PARALLEL" --argjson processors "$(nproc)" \
    --argjson start "$(alone "$ROUNDS")" --slurpfile c "$RESULTS/$NAME-copies.cost" --slurpfile r "$RESULTS/$NAME-restarts.cost" \
    --arg wanted "$START" '{wanted: $wanted, rounds: $rounds, start_seconds: $start, futures: $futures, processors: $processors,
      copies: ($c[0] + {at_once: $at_once}), restarts: ($r[0] + {at_once: $processors})}'
done
