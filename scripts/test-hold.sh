#!/usr/bin/env bash
# What a hibernation does to open connections: of a client outside, and between two machines.
# Needs the cluster of demo/hold/cluster.sh, or for `other` the two servers of
# demo/change/servers.sh. Leaves its results in DIRECTORY. MIB is the memory that the program
# in each machine writes. outside.py and group.py explain the other words.
# HOLD_ON=stock: Virtax 0.1.29 loses a connection on which only the machine speaks. Then this
# test passes only if it finds exactly that. So it also shows that the test can see the fault.
# usage: test-hold.sh outside DIRECTORY MIB here|other [SECONDS...] | group DIRECTORY MIB late|early|between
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
outside) [ $# -gt 0 ] || set -- 1 3 10 30 ;;
group) ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
run "$@"
SILENT=$(wrong '[.wrong[] | select(startswith("push: "))] | length')
OTHER=$(wrong '.wrong[] | select(startswith("push: ") | not)')
if [ "$HOW" = between ]; then
  # The planted fault must be found, and by its own check.
  grep -qxE 'A sent [0-9]+ and knows [0-9]+ answers, B got [0-9]+' <<<"$OTHER" ||
    { echo "FAIL: the planted fault was not found, but: $OTHER" >&2; exit 1; }
  echo "PASS: the planted fault was found"
  exit
fi
[ -z "$OTHER" ] || { echo "FAIL: $OTHER" >&2; exit 1; }
if [ "${HOLD_ON:-}" = stock ]; then
  [ "$SILENT" -gt 0 ] || { echo "FAIL: stock Virtax did not lose the connection this time" >&2; exit 1; }
  echo "PASS: all is right but the known fault of stock Virtax: $SILENT times the machine alone was not heard"
else
  [ "$SILENT" = 0 ] || { echo "FAIL: $(wrong '.wrong | join("; ")')" >&2; exit 1; }
  echo "PASS: every connection went on by itself"
fi
