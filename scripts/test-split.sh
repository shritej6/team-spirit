#!/usr/bin/env bash
# Teleportation in every possible world, on this server's Virtax cluster: the
# running machine is copied while a random request is open, and each copy is
# given another answer. Each world runs twice and must give the same verdict.
# Done right it never fails; with one correction left out it fails in exactly a
# quarter of the worlds, by weight. Then the same between two machines.
# The quantum device is simulated. The results are exact fractions, not estimates.
# usage: test-split.sh PATH_TO_QPU_KO
# Needs the patched monitor (install-vmm.sh). Never run it on a Mac's cluster:
# starting a machine from a point crashes the Linux VM there.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
MODULE=$1
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
at_end() { [ "$1" = 0 ] || clear_runs "$WORK"; rm -rf "$WORK"; }
WORK=$(mktemp -d)

explore() { # name, program, argument for each machine... -> its results in $WORK
  local name=$1 program=$2 machines="" argument; shift 2
  for argument; do
    machines+=" $(scripts/start-machine.sh "$name-$argument-$$" "$MODULE" "demo/$program/program.sh" "$argument")"
  done
  scripts/explore.sh "$machines" "$WORK" "$name" --repeat 1
  cat "$WORK/$name.worlds" "$WORK/$name.json"
}

expect() { # name, failed, passed, unknown, worlds that ended
  jq -e --arg f "$2" --arg p "$3" --arg u "$4" --argjson n "$5" \
    '.failed == $f and .passed == $p and .unknown == $u and ((.worlds.passed // 0) + (.worlds.failed // 0)) == $n' \
    "$WORK/$1.json" >/dev/null || { echo "FAIL: $1 should be failed $2, passed $3, unknown $4, in $5 worlds" >&2; cat "$WORK/$1.log" >&2; exit 1; }
}

explore right teleport right; expect right 0 1 0 4
explore wrong teleport wrong; expect wrong 1/4 3/4 0 6
echo "PASS: 4 worlds with no failure; with one correction left out, exactly 1/4"
explore two-right pair sender receiver; expect two-right 0 1 0 4
explore two-wrong pair sender wrong; expect two-wrong 1/4 3/4 0 6
echo "PASS: the same between two machines that are copied together"
