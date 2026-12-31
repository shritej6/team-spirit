#!/usr/bin/env bash
# Teleportation in every possible world, on this server's Virtax cluster: the
# running machine is copied while a random request is open, and each copy is
# given another answer. Each world runs twice and must give the same verdict.
# Done right it never fails; with one correction left out it fails in exactly a
# quarter of the worlds, by weight.
# usage: test-split.sh PATH_TO_QPU_KO
# Needs the patched monitor (install-vmm.sh). Never run it on a Mac's cluster:
# starting a machine from a point crashes the Linux VM there.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?usage: test-split.sh PATH_TO_QPU_KO}
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT

explore() { # right|wrong -> its results in $WORK
  local machine
  machine=$(scripts/start-machine.sh "teleport-$1-$$" "$MODULE" demo/teleport/program.sh "$1")
  scripts/explore.sh "$machine" "$WORK" "$1" --repeat 1
  cat "$WORK/$1.worlds" "$WORK/$1.json"
}

expect() { # right|wrong, failed, passed, unknown, worlds that ended
  jq -e --arg f "$2" --arg p "$3" --arg u "$4" --argjson n "$5" \
    '.failed == $f and .passed == $p and .unknown == $u and ((.worlds.passed // 0) + (.worlds.failed // 0)) == $n' \
    "$WORK/$1.json" >/dev/null || { echo "FAIL: $1 should be failed $2, passed $3, unknown $4, in $5 worlds" >&2; cat "$WORK/$1.log" >&2; exit 1; }
}

explore right; expect right 0 1 0 4
explore wrong; expect wrong 1/4 3/4 0 6
echo "PASS: 4 worlds with no failure; with one correction left out, exactly 1/4"
