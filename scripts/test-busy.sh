#!/usr/bin/env bash
# A busy nginx: is a copy of it cheaper than a plain restart? docs/BUSY.md has the
# states, the rules and the results. A future is one end of the upgrade: killed at one
# of its steps, or not killed.
# usage: test-busy.sh make DIRECTORY                     the folder and the boot disk, once
#        test-busy.sh plain|copies DIRECTORY STATE HOW COUNT AT_ONCE   one measurement
#        test-busy.sh quick|all DIRECTORY                every measurement of one host
#        test-busy.sh closer DIRECTORY                   the points near the break-even
#        test-busy.sh faults DIRECTORY                   did both ways find the planted ones?
#        test-busy.sh clean DIRECTORY                    removes the folder and the disk
# STATE is open-N or past-N, HOW is now, before or cut; COUNT futures, or `every`.
# MODULE is the path of qpu.ko. RUN names this host, and turns the order.
# Appends its lines to DIRECTORY/lines.jsonl. Needs Docker, and Virtax for copies.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
WHAT=${1:?what}; mkdir -p "${2:?directory}"; FOLDER=$(cd "$2" && pwd); shift 2
HERE=demo/busy; ROOT=$FOLDER/root; POOL=/var/lib/virtax/pool.img
MOST=900 # seconds for one measurement: one that hangs is ended, and its run fails
BUSY_STATES="open-20 open-100 open-400 open-1600 past-1000 past-4000"
. scripts/env.sh
. scripts/images.sh
WATCHER=
at_end() { [ -z "$WATCHER" ] || sudo pkill -P "$WATCHER" || true; }
. scripts/made.sh

files() { # FOLDER: what both the plain root and the boot disk get in /opt
  mkdir "$1/shield" "$1/upgrade" "$1/nginx-start" "$1/busy"
  cp shield/*.py "$1/shield/"
  for build in build build-before; do
    mkdir "$1/shield/$build"
    cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$1/shield/$build/"
  done
  cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$1/upgrade/"
  cp demo/nginx-start/timed.py "$1/nginx-start/"
  cp "$HERE/busy.py" "$HERE/setup.sh" demo/qpu.py "$1/busy/"
}

# The same files as a folder for plain processes, and as a boot disk for Virtax.
make() {
  local files box machine disk how
  files=$(mktemp -d); files "$files"
  box=$(docker run -d --privileged -v "$files:/files:ro" "$UBUNTU" sh -ec 'cp -r /files/. /opt; sh /opt/busy/setup.sh')
  [ "$(docker wait "$box")" = 0 ] || { docker logs "$box" >&2; exit 1; }
  # A container gives us the folder: its files are copied out, and it is removed.
  mkdir "$ROOT"
  docker export "$box" | sudo tar -x -C "$ROOT"
  docker rm "$box" >/dev/null
  scripts/cached-disk.sh busy "$UBUNTU" "$files" 'sh /opt/busy/setup.sh' >"$FOLDER/disk"
  rm -r "$files"
  disk=$(vx disk copy "$(cat "$FOLDER/disk")" --name busy-look "${MINE[@]}" --json | jq -r .id)
  machine=$(vx machine create "$disk" --name busy-look "${MINE[@]}" --wait --json -- sleep 600 | jq -r .id)
  for how in now before cut; do # both ways must kill at the same steps
    vx machine exec "$machine" -- cat "/opt/upgrade/steps-$how" >"$FOLDER/$how.steps"
    cmp "$FOLDER/$how.steps" "$ROOT/opt/upgrade/steps-$how" >&2 ||
      { echo "FAIL: the upgrade takes other steps in a machine than outside" >&2; exit 1; }
  done
  vx machine stop "$machine" --force --wait >/dev/null
  vx machine remove "$machine" --disks all >/dev/null
}

copies() { # with the start of the machine and its preparation, which the copies share
  local disk machine
  disk=$(vx disk copy "$(cat "$FOLDER/disk")" --name "busy-$$" --label "team-spirit-run=$MADE_BY" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  machine=$(BOOT_DISK=$disk MEMORY=1024M scripts/start-machine.sh "busy-$$" "${MODULE:?driver}" "$HERE/program.sh" "$STATE $HOW $COUNT")
  echo "$machine" >"$WORK/machine"
  scripts/explore.sh "$machine" "$WORK" copies --models "$WORK/models" --parallel "$AT_ONCE" --world-seconds 180 --vx "$WORK/vx"
}
# shellcheck disable=SC2024 # the results are to be this user's files
plain() { sudo python3 "$HERE/restarts.py" "$ROOT" "$WORK/space" "$STATE" "$HOW" "$COUNT" "$AT_ONCE" >"$WORK/futures"; }

measure() { # way, state, how, count, at once: watches the host meanwhile, and adds the lines
  local way=$1 began ended total; STATE=$2 HOW=$3 COUNT=$4 AT_ONCE=$5
  total=$(($(jq length "$FOLDER/$HOW.steps") + 1))
  [ "$COUNT" != every ] || COUNT=$total
  WORK=$FOLDER/$way-$STATE-$HOW-$COUNT-$AT_ONCE
  mkdir -p "$WORK/space"; cp demo/nginx-start/timed-vx.sh "$WORK/vx"
  jq -nc --argjson n "$COUNT" '{kill: {one_of: [range($n) | "1/\($n)"]}}' >"$WORK/models"
  export HERE ROOT FOLDER WORK STATE HOW COUNT AT_ONCE
  sudo python3 demo/nginx-start/watch.py "$WORK/watch" "$POOL" &
  WATCHER=$!
  sleep 2
  began=$(date +%s.%N)
  scripts/cpu-seconds.sh "$WORK/cost" timeout "$MOST" bash -euo pipefail -c "$way"
  ended=$(date +%s.%N)
  sleep 3
  sudo pkill -P "$WATCHER" || true
  wait "$WATCHER" || true
  WATCHER=
  python3 demo/nginx-start/record.py "$way" "$STATE $HOW $COUNT" "$AT_ONCE" "${RUN:-0}" "$WORK" "$began" "$ended" \
    "$(cat "$WORK/machine" 2>/dev/null)" >"$WORK/lines"
  cat "$WORK/lines" >>"$FOLDER/lines.jsonl"
  jq -c 'select(.kind == "whole") | [.way, .how, .at_once, .seconds, .processor_seconds, .verdicts]' "$WORK/lines"
}

both() { # state, how, count, at once...: each way in turn, the first one changes each time
  local state=$1 how=$2 count=$3 at_once way ways; shift 3
  for at_once in "$@"; do
    ways=(plain copies plain)
    for way in "${ways[@]:$(((${RUN:-0} + TURN) % 2)):2}"; do measure "$way" "$state" "$how" "$count" "$at_once"; done
    TURN=$((TURN + 1))
  done
}

# The full plan of docs/BUSY.md for one host.
all() {
  local state count
  for state in $BUSY_STATES; do measure plain "$state" now 3 1; done # the preparation by itself
  for state in $BUSY_STATES; do both "$state" now every 4 8; done
  for count in 6 16; do
    for state in open-20 open-400 open-1600; do both "$state" now "$count" 4 8; done
  done
  both open-400 cut every 4
  both open-400 before every 4
}

closer() { # the points that demo/busy/closer.py names, and one planted fault
  local state
  for state in open-200 past-300; do measure plain "$state" now 3 1; both "$state" now every 4 8; done
  both past-4000 now 6 4 8; both past-4000 now 16 4 8; both past-1000 now 16 4 8
  both open-1600 now 26 4 8; both open-400 now 30 4 8
  both open-400 cut every 4
}

faults() { # every future of a planted fault ended the same both ways, and some failed
  jq -se '[.[] | select(.kind == "future" and (.how | test(" (cut|before) ")))]
    | group_by(.how) | map({how: .[0].how, ways: (group_by(.way) | map({way: .[0].way, failed: [.[] | select(.passed == false) | .number] | unique}))})
    | (.[] | tojson | stderr | empty), (length > 0 and all(.[]; (.ways | length) == 2 and .ways[0].failed == .ways[1].failed and (.ways[0].failed | length) > 0))' \
    "$FOLDER/lines.jsonl" >/dev/null || { echo "FAIL: a planted fault was not found by both ways alike" >&2; exit 1; }
}

clean() {
  sudo rm -rf "${FOLDER:?}/root"
  [ ! -s "$FOLDER/disk" ] || vx disk remove "$(cat "$FOLDER/disk")" >/dev/null
}

# measure runs each way in a shell of its own, under timeout, so that shell must know them.
export -f copies plain
export MODULE=${MODULE:-}
TURN=0
case $WHAT in
make | all | closer | faults | clean) "$WHAT" ;;
plain | copies) measure "$WHAT" "${1:?state}" "${2:?how}" "${3:?count}" "${4:?at once}" ;;
quick)
  for STATE in open-20 open-1600 past-4000; do measure plain "$STATE" now 3 1; done
  both open-20 now 6 4; both open-1600 now 6 4; both past-4000 now 6 4; both open-400 cut every 4 ;;
*) echo "nothing called $WHAT" >&2; exit 2 ;;
esac
