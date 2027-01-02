#!/usr/bin/env bash
# Is a copy of a running machine cheaper than starting again, for a real
# program? Every future of the upgrade mission needs nginx with customers
# connected. Each way runs the same futures and the same checks on this host.
# usage: test-nginx-start.sh root|disk DIRECTORY          prepares a way, once
#        test-nginx-start.sh plain|copies|fresh DIRECTORY HOW AT_ONCE
#        test-nginx-start.sh again DIRECTORY HOW AT_ONCE NUMBER TIMES
#        test-nginx-start.sh idle DIRECTORY
# root, plain: processes on ordinary Linux, without Virtax. disk, copies, fresh:
# Virtax machines, copied from a running one or started anew. again: one future
# many times as plain processes, for DIRECTORY/again.jsonl. HOW is now, before
# or cut, as in test-upgrade.sh. Appends its lines to DIRECTORY/lines.jsonl.
# MODULE is the path of qpu.ko, for copies. RUN names this host in the lines.
# root needs Docker. It comes before disk, which compares its steps with those of root.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/images.sh
WAY=${1:?way}; mkdir -p "${2:?directory}"; FOLDER=$(cd "$2" && pwd); HOW=${3:-}; AT_ONCE=${4:-0}
HERE=demo/nginx-start; ROOT=$FOLDER/root; POOL=/var/lib/virtax/pool.img
ROOTLY=(sudo "--preserve-env=VIRTAX_API,VIRTAX_API_KEY")
case $WAY in disk | copies | fresh) . scripts/env.sh ;; esac

files() { # FOLDER: what both the plain root and the boot disk get in /opt
  mkdir "$1/shield" "$1/upgrade" "$1/nginx-start"
  cp shield/*.py "$1/shield/"
  for build in build build-before; do
    mkdir "$1/shield/$build"
    cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$1/shield/$build/"
  done
  cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$1/upgrade/"
  cp "$HERE/timed.py" demo/qpu.py "$1/nginx-start/"
}

make_root() { # an Ubuntu 24.04 with nginx, as a folder
  local box
  box=$(docker run -d --privileged -v "$FILES:/files:ro" "$UBUNTU" \
    sh -ec 'cp -r /files/. /opt; sh /opt/upgrade/setup.sh')
  [ "$(docker wait "$box")" = 0 ] || { docker logs "$box" >&2; exit 1; }
  mkdir "$ROOT"
  docker export "$box" | sudo tar -x -C "$ROOT"
  docker rm "$box" >/dev/null
}

make_disk() { # the same as a boot disk, whose steps must be the same
  local machine how
  scripts/cached-disk.sh nginx-start "$UBUNTU" "$FILES" 'sh /opt/upgrade/setup.sh' >"$FOLDER/disk"
  machine=$(vx machine create "$(vx disk copy "$(cat "$FOLDER/disk")" --name look --json | jq -r .id)" --name look --wait --json -- sleep 600 | jq -r .id)
  for how in now before cut; do
    vx machine exec "$machine" -- cat "/opt/upgrade/steps-$how" >"$FOLDER/$how.steps"
    cmp "$FOLDER/$how.steps" "$ROOT/opt/upgrade/steps-$how" >&2 ||
      { echo "FAIL: the upgrade takes other steps in a machine than outside" >&2; exit 1; }
    python3 demo/upgrade/model.py "$FOLDER/$how.steps" >"$FOLDER/$how.models"
  done
  vx machine stop "$machine" --force --wait >/dev/null
  vx machine remove "$machine" --disks all >/dev/null
}

copies() { # with the start of the machine, which the copies share
  local disk machine
  disk=$(vx disk copy "$(cat "$FOLDER/disk")" --name "copies-$$" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  machine=$(BOOT_DISK=$disk MEMORY=512M scripts/start-machine.sh "copies-$$" "${MODULE:?driver}" "$HERE/program.sh" "$HOW")
  echo "$machine" >"$WORK/machine"
  scripts/explore.sh "$machine" "$WORK" copies --models "$FOLDER/$HOW.models" --parallel "$AT_ONCE" --world-seconds 90 --vx "$WORK/vx"
}
# shellcheck disable=SC2024 # the results are to be this user's files
plain() { sudo python3 "$HERE/race.py" plain "$HOW" "$FUTURES" "$AT_ONCE" "$ROOT" "$WORK/space" >"$WORK/futures"; }
fresh() { python3 "$HERE/race.py" fresh "$HOW" "$FUTURES" "$AT_ONCE" "$(cat "$FOLDER/disk")" >"$WORK/futures"; }

measure() { # runs $WAY while the host is watched, and adds its lines
  local began ended watcher pool=()
  sudo test -e "$POOL" && pool=("$POOL")
  "${ROOTLY[@]}" python3 "$HERE/watch.py" "$WORK/watch" "${pool[@]}" &
  watcher=$!
  sleep 2
  began=$(date +%s.%N)
  scripts/cpu-seconds.sh "$WORK/cost" bash -euo pipefail -c "$WAY"
  ended=$(date +%s.%N)
  sleep 10
  sudo pkill -P "$watcher" || true
  wait "$watcher" || true
  python3 "$HERE/record.py" "$WAY" "$HOW" "$AT_ONCE" "${RUN:-0}" "$WORK" "$began" "$ended" \
    "$(cat "$WORK/machine" 2>/dev/null)" >"$WORK/lines"
  cat "$WORK/lines" >>"$FOLDER/lines.jsonl"
  grep '"kind": "whole"' "$WORK/lines"
}

case $WAY in
root | disk)
  FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
  files "$FILES"
  BEGAN=$(date +%s%N); "make_$WAY"
  awk -v run="${RUN:-0}" -v way="$WAY" -v ns=$(($(date +%s%N) - BEGAN)) \
    'BEGIN { printf "{\"kind\": \"made\", \"run\": \"%s\", \"way\": \"%s\", \"seconds\": %.1f}\n", run, way, ns / 1e9 }' | tee -a "$FOLDER/lines.jsonl" ;;
idle)
  scripts/cpu-seconds.sh "$FOLDER/idle" sleep 20
  jq -c --arg run "${RUN:-0}" '{kind: "idle", run: $run} + .' "$FOLDER/idle" | tee -a "$FOLDER/lines.jsonl" ;;
again)
  mkdir -p "$FOLDER/space"
  sudo python3 "$HERE/race.py" plain "$HOW" "${5:?number}x${6:?times}" "$AT_ONCE" "$ROOT" "$FOLDER/space" |
    jq -c --arg run "${RUN:-0}" --arg how "$HOW" --argjson at_once "$AT_ONCE" '{kind: "again", run: $run, how: $how, at_once: $at_once} + .' >>"$FOLDER/again.jsonl"
  jq -sc 'group_by([.run, .at_once])[] | {run: .[0].run, at_once: .[0].at_once, number: .[0].number} + (group_by(.note) | map({(.[0].note): length}) | add)' "$FOLDER/again.jsonl" ;;
plain | copies | fresh)
  FUTURES=$(($(jq length "$ROOT/opt/upgrade/steps-${HOW:?how}") + 1))
  WORK=$FOLDER/$WAY-$HOW-$AT_ONCE${TAG:+-$TAG}
  mkdir -p "$WORK/space"; cp "$HERE/timed-vx.sh" "$WORK/vx"
  export HERE ROOT FOLDER WORK HOW AT_ONCE FUTURES MODULE
  # measure runs the way in a shell of its own, which must know these functions.
  export -f copies plain fresh
  measure ;;
*) echo "no way called $WAY" >&2; exit 2 ;;
esac
