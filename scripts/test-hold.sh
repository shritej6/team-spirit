#!/usr/bin/env bash
# What a hibernation does to open connections: of a client outside, and between two machines.
# Needs the cluster of demo/hold/cluster.sh. Leaves its results in DIRECTORY.
# MIB is the memory that the program in each machine writes. group is explained in group.py.
# usage: test-hold.sh outside DIRECTORY MIB [SECONDS...] | group DIRECTORY MIB late|early|between
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
WHAT=$1 OUT=$2 MIB=$3; shift 3
case $WHAT in
outside)
  [ $# -gt 0 ] || set -- 1 3 10 30
  python3 -B demo/hold/outside.py "$OUT" "$PYTHON_SLIM" "$MIB" "$@" ;;
group)
  if python3 -B demo/hold/group.py "$OUT" "$PYTHON_SLIM" "$MIB" "$1"; then CODE=0; else CODE=$?; fi
  [ "$1" = between ] || exit "$CODE"
  # The planted fault must be found, and by its own check.
  jq -e '.wrong | length == 1 and (.[0] | test("^A sent .* and knows .* answers, B got"))' "$OUT/group.json" >/dev/null ||
    { echo "FAIL: the planted fault was not found" >&2; exit 1; }
  echo "PASS: the planted fault was found" ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
