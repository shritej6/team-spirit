#!/usr/bin/env bash
# What a hibernation does to open connections: of a client outside, and between two machines.
# Needs the cluster of demo/hold/cluster.sh, or for `other` the two servers of
# demo/change/servers.sh. Leaves its results in DIRECTORY. MIB is the memory that the program
# in each machine writes. outside.py and group.py explain the other words.
# HOLD_KNOWN names the faults that these programs are known to have: push, a connection on which
# only the machine speaks stays silent after the wake. name, a held machine is not found by its
# name. The test passes only if it finds each of them and nothing else, so it also shows that it
# can see them. Virtax 0.1.29 has both.
# commit and abort are outside with a change of the machine in the place of its hibernation.
# usage: test-hold.sh outside|commit|abort DIRECTORY MIB here|other [SECONDS...] | group DIRECTORY MIB late|early|between
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
WHAT=$1 OUT=$2 MIB=$3 HOW=$4; shift 4

run() { # the program and its words. Its own verdict is read from its file, below.
  rm -f "$OUT/$WHAT.json"
  python3 -B "demo/hold/$WHAT.py" "$OUT" "$PYTHON_SLIM" "$MIB" "$HOW" "$@" || [ -s "$OUT/$WHAT.json" ]
}
wrong() { jq -r "$1" "$OUT/$WHAT.json"; }

case $WHAT in
outside | commit | abort)
  [ $# -gt 0 ] || set -- 1 3 10 30
  [ "$WHAT" != outside ] || set -- hibernate "$@"
  [ "$WHAT" = outside ] || set -- "$WHAT" "$@"
  WHAT=outside ;;
group) ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
run "$@"
OTHER=$(wrong '.wrong[] | select(test("^(push|name): ") | not)')
if [ "$HOW" = between ]; then
  # The planted fault must be found, and by its own check.
  grep -qxE 'A sent [0-9]+ and knows [0-9]+ answers, B got [0-9]+' <<<"$OTHER" ||
    { echo "FAIL: the planted fault was not found, but: $OTHER" >&2; exit 1; }
  echo "PASS: the planted fault was found"
  exit
fi
[ -z "$OTHER" ] || { echo "FAIL: $OTHER" >&2; exit 1; }
for fault in push name; do
  FOUND=$(wrong "[.wrong[] | select(startswith(\"$fault: \"))] | length")
  case " ${HOLD_KNOWN:-} " in
  *" $fault "*) [ "$FOUND" -gt 0 ] || { echo "FAIL: the known fault $fault did not show this time" >&2; exit 1; } ;;
  *) [ "$FOUND" = 0 ] || { echo "FAIL: $(wrong '.wrong | join("; ")')" >&2; exit 1; } ;;
  esac
done
echo "PASS: memory, disks and connections are right${HOLD_KNOWN:+, but for the known faults: $HOLD_KNOWN}"
