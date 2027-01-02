#!/usr/bin/env bash
# What a hibernation does to open connections: of a client outside, and between two machines.
# Needs the cluster of demo/hold/cluster.sh. Leaves its results in DIRECTORY.
# usage: test-hold.sh outside DIRECTORY [MIB [SECONDS...]]
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
WHAT=$1 OUT=$2 MIB=${3:-0}; shift 2; [ $# = 0 ] || shift
case $WHAT in
outside)
  [ $# -gt 0 ] || set -- 1 3 10 30
  python3 -B demo/hold/outside.py "$OUT" "$PYTHON_SLIM" "$MIB" "$@" ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
