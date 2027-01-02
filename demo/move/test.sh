#!/usr/bin/env bash
# Moves a machine between two servers while the upgrade in it is half done (move.py), or
# while its question to the simulated quantum device is open.
# usage: test.sh DIRECTORY upgrade NAME HOW move|stay [STEPS]
#        test.sh DIRECTORY device PATH_TO_QPU_KO [MOVES]
# Needs the cluster of cluster.sh, and for the upgrade the shield in shield/build and
# in shield/build-patient (patient.sh). summary.py judges NAME.jsonl. device judges itself.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/../.."
. scripts/env.sh
. scripts/images.sh
mkdir -p "$1"; OUT=$(cd "$1" && pwd); WHAT=$2; shift 2

# scripts/make-disk.sh asks for more than a small server has. This gives it less.
vx() {
  local words=("$@") i
  for i in "${!words[@]}"; do case ${words[i]} in
    --cpus) words[i + 1]=1 ;;
    --memory) [ "${words[i + 1]}" != 4G ] || words[i + 1]=1G ;;
  esac; done
  command vx "${words[@]}"
}
export -f vx

make() { # folder: the id of a boot disk with nginx, the shield and this test
  # The last part of that setup lists the steps of other tests, which takes minutes here.
  scripts/cached-disk.sh move "$UBUNTU" "$1" \
    'sed "/^for how in/Q" /opt/upgrade/setup.sh >/tmp/setup.sh && sh /tmp/setup.sh && sh /opt/move/setup.sh'
}

upgrade() { # name, how, move|stay, steps
  local files disk build; files=$(mktemp -d)
  mkdir "$files/shield" "$files/upgrade" "$files/instant" "$files/move"
  cp shield/*.py "$files/shield/"
  for build in build build-patient; do
    mkdir "$files/shield/$build"
    cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$files/shield/$build/"
  done
  cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$files/upgrade/"
  cp demo/instant/*.py "$files/instant/"
  cp demo/move/{server,customers}.py demo/move/setup.sh "$files/move/"
  # A try more: inside two virtual machines, a command in a new machine can go unanswered.
  disk=$(make "$files") || disk=$(make "$files")
  rm -r "$files"
  python3 demo/move/move.py "$OUT" "$1" "$disk" "${@:2}"
}

held_program() { # open|lost -> the teleportation program of demo/teleport, with a stop
  # shellcheck disable=SC2016 # these words belong to the program
  local first='FIRST=$(measure 0)' stop='touch /held'
  # shellcheck disable=SC2016
  [ "$1" = open ] || stop='touch /held; until [ -e /on ]; do sleep 0.1; done; ask $RESET 3 0 0'
  grep -qxF "$first" demo/teleport/program.sh || { echo "the program has changed" >&2; exit 1; }
  awk -v first="$first" -v stop="$stop" '$0 == first { print stop } { print }' demo/teleport/program.sh
}

device() { # driver, moves. Nobody answers the question before the last move: the engine starts after it
  local module=$1 moves=${2:-4} how want machine number from failed passed address
  # The engine runs on the control node. Each server passes the questions of its machines on.
  sudo mkdir -p /run/virtax-quantum
  for address in $(vx node list --json | jq -r '.. | objects | select(.name? // "" | startswith("worker-")) | .at'); do
    USER=ubuntu scripts/relay-engine.sh "$address"
  done
  for want in "open 0 1" "lost 1/2 1/2"; do
    read -r how failed passed <<<"$want"
    held_program "$how" >"$OUT/device-$how.sh"
    machine=$(scripts/start-machine.sh "move-device-$how" "$module" "$OUT/device-$how.sh" right)
    vx machine exec "$machine" -- touch /go
    vx machine exec "$machine" -- sh -c 'until [ -e /held ]; do sleep 0.1; done; sleep 1'
    for ((number = 1; number <= moves; number++)); do
      from=$(vx machine get "$machine" --json | jq -r .on)
      vx machine move "$machine" --to "worker-$((1 - ${from#worker-}))" --wait
      [ "$(vx machine get "$machine" --json | jq -r .on)" != "$from" ] || { echo "FAIL: not moved from $from" >&2; exit 1; }
    done
    vx machine exec "$machine" -- touch /on
    scripts/explore.sh "$machine" "$OUT" "device-$how"
    jq -e --arg f "$failed" --arg p "$passed" '.failed == $f and .passed == $p and .unknown == "0"' "$OUT/device-$how.json" >/dev/null ||
      { echo "FAIL: $how should be failed $failed, passed $passed" >&2; cat "$OUT/device-$how.json" "$OUT/device-$how.worlds" >&2; exit 1; }
    echo "$how: failed $failed, passed $passed, unknown 0, after $moves moves"
  done
}

case $WHAT in
upgrade | device) "$WHAT" "$@" ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
