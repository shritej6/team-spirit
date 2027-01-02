#!/usr/bin/env bash
# Both halves in one machine. The shield upgrades a running nginx to quantum-safe
# key exchange. A program then teleports a qubit's state, and its two measured
# bits travel through that nginx. The machine is copied with the connections
# open, and all of the possible worlds must end right. With one correction left out,
# exactly a quarter must fail. The quantum device is simulated.
# Needs a cluster on x86-64 with our monitor.
# usage: test-join.sh PATH_TO_QPU_KO, with the shield built in shield/build
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=$1
[ -f shield/build/oqsprovider.so ] || { echo "build the shield first: scripts/build-shield.sh" >&2; exit 1; }
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/files/shield/build" "$WORK/files/join"
cp shield/*.py "$WORK/files/shield/"
cp shield/build/{agent.so,inject,oqsprovider.so} "$WORK/files/shield/build/"
cp demo/join/* demo/qpu.py "$WORK/files/join/"
export BOOT_DISK MEMORY=512M
INSTALLED=$(scripts/make-disk.sh join "$UBUNTU" "$WORK/files" 'sh /opt/join/setup.sh')

explore() { # right|wrong -> its results in $WORK
  local machine
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "join-$1" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  machine=$(scripts/start-machine.sh "join-$1-$$" "$MODULE" demo/join/program.sh "$1")
  # A program that stops early leaves its reason in the machine, which is gone
  # by the time the world is given up.
  (sleep 15; vx machine exec "$machine" -- cat /log >"$WORK/$1.guest" 2>/dev/null || true) &
  scripts/explore.sh "$machine" "$WORK" "$1" --world-seconds 30
  cat "$WORK/$1.worlds" "$WORK/$1.json"
}

expect() { # right|wrong, failed, passed, worlds that ended
  jq -e --arg f "$2" --arg p "$3" --argjson n "$4" \
    '.failed == $f and .passed == $p and .unknown == "0" and ((.worlds.passed // 0) + (.worlds.failed // 0)) == $n' \
    "$WORK/$1.json" >/dev/null || { echo "FAIL: $1 should be failed $2, passed $3, in $4 worlds" >&2; cat "$WORK/$1.guest" >&2 || true; exit 1; }
}

explore right; expect right 0 1 4
explore wrong; expect wrong 1/4 3/4 6
vx disk remove "$INSTALLED" >/dev/null
echo "PASS: teleportation over an nginx that was upgraded while it ran, in every world"
