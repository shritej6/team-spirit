#!/usr/bin/env bash
# Why is the same work slower in a machine that was just copied? Runs the nginx
# futures of test-nginx-start.sh one at a time, and counts where the time goes.
# usage: test-copy-speed.sh cause DIRECTORY        copies and fresh machines
#        test-copy-speed.sh size DIRECTORY MEMORY  copies of a machine this big
#        test-copy-speed.sh parts DIRECTORY       copies with our patch off, on, and
# with the same pages brought in, but for reading alone
#        test-copy-speed.sh memory DIRECTORY [leak]  is each copy's memory its own?
#        test-copy-speed.sh compare DIRECTORY BEFORE AFTER   two monitors, and plain
# restarts, at every setting, in an order that turns with RUN (1, 2, 3).
# size, parts and leak need the monitor built with demo/copy-speed/trial.patch.
# DIRECTORY is one that test-nginx-start.sh has made `root` and `disk` in. MODULE
# and RUN are as there. Needs bpftrace. Each line of DIRECTORY/split.jsonl is
# the middle future of one measurement. What is counted makes the work slower, so
# each is also run without: compare times only among those.
# The trial monitor reads /run/virtax-warm-trial to know what to switch off or break.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
WHAT=${1:?what}; FOLDER=$(cd "${2:?directory}" && pwd); RUN=${RUN:-0} HOST=${RUN:-0}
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
  local disk machine work=$FOLDER/size-$1-$RUN began ended
  . scripts/env.sh
  mkdir -p "$work"; cp demo/nginx-start/timed-vx.sh "$work/vx"
  disk=$(vx disk copy "$(cat "$FOLDER/disk")" --name "size-$RUN-$$" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  machine=$(BOOT_DISK=$disk MEMORY=$1 scripts/start-machine.sh "size-$RUN-$$" "${MODULE:?driver}" demo/nginx-start/program.sh now)
  python3 demo/nginx-start/watch.py "$work/watch" & local watcher=$!
  sleep 1; began=$(date +%s.%N)
  scripts/cpu-seconds.sh "$work/cost" scripts/explore.sh "$machine" "$work" copies --models "$FOLDER/now.models" --parallel 1 --world-seconds 90 --vx "$work/vx"
  ended=$(date +%s.%N)
  sleep 1; kill "$watcher"; wait "$watcher" || true
  python3 demo/nginx-start/record.py copies now 1 "$RUN" "$work" "$began" "$ended" "$machine" | tee -a "$FOLDER/lines.jsonl" | grep '"kind": "whole"'
}

# Sets what the trial monitor does, and forgets the lists of pages that older copies left.
trial() { echo "$1" | sudo tee /run/virtax-warm-trial >/dev/null; sudo rm -rf /run/virtax-warm; }

memory() { # prints how many copies passed, failed and gave no verdict
  local disk machine work=$FOLDER/memory-$1
  . scripts/env.sh
  mkdir -p "$work"
  echo '{"mark": {"one_of": ["1/12","1/12","1/12","1/12","1/12","1/12","1/12","1/12","1/12","1/12","1/12","1/12"]}}' >"$work/models"
  disk=$(vx disk copy "$(cat "$FOLDER/disk")" --name "memory-$1-$$" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  machine=$(BOOT_DISK=$disk MEMORY=512M scripts/start-machine.sh "memory-$1-$$" "${MODULE:?driver}" "$PROBE/memory.sh")
  scripts/explore.sh "$machine" "$work" copies --models "$work/models" --parallel 4 --world-seconds 60 >&2
  jq -sc 'map(select(.answer != null)) | {passed: map(select(.state == "passed")) | length, failed: map(select(.state == "failed")) | length, all: length}' "$work/copies.worlds"
}

case $WHAT in
compare)
  ways=(plain before after plain before)
  for way in "${ways[@]:$(((RUN - 1) % 3)):3}"; do
    name=copies settings=${COPIES:-1 2 4 8 16} run=$RUN-$way
    case $way in
    plain) name=plain settings=${PLAIN:-1 2 4 8 16 32} run=$RUN ;;
    before) sudo scripts/install-vmm.sh "${3:?monitor before}" ;;
    after) sudo scripts/install-vmm.sh "${4:?monitor after}" ;;
    esac
    sleep 5
    for at_once in $settings; do
      for how in ${HOWS:-cut now before}; do
        # RUN turns the order above, and here names the way in the lines.
        RUN=$run TAG=$way scripts/test-nginx-start.sh "$name" "$FOLDER" "$how" "$at_once"
      done
    done
  done ;;
memory)
  FOUND=$(memory "${3:-sound}"); echo "$FOUND"
  sudo ls -l /run/virtax-warm
  [ -n "$(sudo ls /run/virtax-warm)" ] || { echo "FAIL: no list was left, so nothing was tested" >&2; exit 1; }
  case ${3:-sound} in
  sound) jq -e '.passed == 12 and .all == 12' <<<"$FOUND" >/dev/null || { echo "FAIL: a copy's memory is not its own" >&2; exit 1; } ;;
  leak) jq -rs 'map(select(.state == "failed") | .note)[0]' "$FOLDER/memory-leak/copies.worlds"
    jq -e '.failed > 0' <<<"$FOUND" >/dev/null || { echo "FAIL: the planted leak between copies was not found" >&2; exit 1; } ;;
  *) echo "there is no memory test $3: say sound or leak" >&2; exit 2 ;;
  esac ;;
parts) # off, as before the patch, comes first and last: does the host drift?
  for turn in 1-off 2-on 3-read 4-on 5-off; do
    trial "${turn#*-}"
    RUN=$HOST-$turn-4; TAG=$turn scripts/test-nginx-start.sh copies "$FOLDER" now 4
    RUN=$HOST-$turn; counted copies env TAG=$turn scripts/test-nginx-start.sh copies "$FOLDER" now 1
  done ;;
cause)
  for way in copies fresh; do
    RUN=$HOST; TAG=plain scripts/test-nginx-start.sh "$way" "$FOLDER" now 1
    RUN=$HOST-counted; counted "$way" env TAG=counted scripts/test-nginx-start.sh "$way" "$FOLDER" now 1
  done ;;
size)
  for part in off on; do
    trial "$part"
    RUN=$HOST-${3:?memory}-$part; counted copies sized "$3"
  done ;;
*) echo "nothing called $WHAT" >&2; exit 2 ;;
esac
