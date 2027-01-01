#!/usr/bin/env bash
# Why is the same work slower in a machine that was just copied? Runs the nginx
# futures of test-nginx-start.sh one at a time, and counts where the time goes.
# usage: test-copy-speed.sh cause DIRECTORY        copies and fresh machines
#        test-copy-speed.sh size DIRECTORY MEMORY  copies of a machine this big
# DIRECTORY is one that test-nginx-start.sh has made `root` and `disk` in. MODULE
# and RUN are as there. Needs bpftrace. Each line of DIRECTORY/split.jsonl is
# the middle future of one measurement. What is counted makes the work slower, so
# each is also run without: compare times only among those.
set -euo pipefail
cd "$(dirname "$0")/.."
WHAT=${1:?cause or size}; FOLDER=$(cd "${2:?directory}" && pwd); RUN=${RUN:-0}
PROBE=demo/copy-speed; export MODULE RUN

counted() { # way, command...: runs it while the kernel counts, and adds its split
  local way=$1 trace=$FOLDER/trace-$1-$RUN clock counter; shift
  clock=$(python3 -c 'import time; print(time.time() - time.clock_gettime(time.CLOCK_MONOTONIC))')
  sudo BPFTRACE_MAX_MAP_KEYS=1000000 bpftrace -f json -o "$trace" "$PROBE/exits.bt" &
  counter=$!
  sleep 8                                 # until its probes are in
  "$@"
  sudo pkill -INT -x bpftrace
  wait "$counter" || { echo "FAIL: nothing was counted" >&2; exit 1; }
  sudo chmod a+r "$trace"
  python3 "$PROBE/split.py" "$trace" "$clock" "$FOLDER/lines.jsonl" "$way" "$RUN" | tee -a "$FOLDER/split.jsonl"
}

sized() { # the copies of test-nginx-start.sh, of a machine with this much memory
  local disk machine work=$FOLDER/size-$1-$RUN began
  . scripts/env.sh
  mkdir -p "$work"; cp demo/nginx-start/timed-vx.sh "$work/vx"
  disk=$(vx disk copy "$(cat "$FOLDER/disk")" --name "size-$1-$$" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  machine=$(BOOT_DISK=$disk MEMORY=$1 scripts/start-machine.sh "size-$1-$$" "${MODULE:?driver}" demo/nginx-start/program.sh now)
  python3 demo/nginx-start/watch.py "$work/watch" & local watcher=$!
  sleep 1; began=$(date +%s.%N)
  scripts/cpu-seconds.sh "$work/cost" scripts/explore.sh "$machine" "$work" copies --models "$FOLDER/now.models" --parallel 1 --world-seconds 90 --vx "$work/vx"
  sleep 1; kill "$watcher"; wait "$watcher" || true
  python3 demo/nginx-start/record.py copies now 1 "$RUN" "$work" "$began" "$(date +%s.%N)" "$machine" | tee -a "$FOLDER/lines.jsonl" | grep '"kind": "whole"'
}

case $WHAT in
cause)
  for way in copies fresh; do
    TAG=plain scripts/test-nginx-start.sh "$way" "$FOLDER" now 1
    (export RUN="$RUN-counted"; counted "$way" env TAG=counted scripts/test-nginx-start.sh "$way" "$FOLDER" now 1)
  done ;;
size)
  RUN="$RUN-${3:?memory}"; counted copies sized "$3" ;;
*) echo "nothing called $WHAT" >&2; exit 2 ;;
esac
