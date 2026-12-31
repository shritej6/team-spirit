#!/usr/bin/env bash
# Runs the futures of a machine from start-machine.sh: starts the engine, lets
# the program begin, waits. Leaves NAME.db (the ledger), NAME.json (the totals),
# NAME.worlds (one record a line), NAME.log and NAME.seconds in DIRECTORY, and
# has the independent checker recalculate the totals.
# usage: explore.sh MACHINE DIRECTORY NAME [ENGINE_OPTION...]
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MACHINE=${1:?machine}; OUT=${2:?directory}/${3:?name}; shift 3
[ "$(uname -m)" = x86_64 ] || { echo "refused: starting a machine from a point crashes the Linux VM on a Mac" >&2; exit 2; }
START=$(date +%s%N)
# shellcheck disable=SC2024 # the results are to be this user's files
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine explore \
  --ledger "$OUT.db" --machine "$MACHINE" "$@" >"$OUT.json" 2>"$OUT.log" &
ENGINE=$!
vx machine exec "$MACHINE" -- touch /go
wait "$ENGINE" || { tail -40 "$OUT.log" >&2; exit 1; }
awk -v ns=$(($(date +%s%N) - START)) 'BEGIN { printf "%.1f\n", ns / 1e9 }' >"$OUT.seconds"
# A run stopped by its limit has kept its points, to go on from. Not here.
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$OUT.db"
python3 -m engine export --ledger "$OUT.db" >"$OUT.worlds"
grep -E ' (WARNING|ERROR) ' "$OUT.log" | tail -20 >&2 || true
# shellcheck disable=SC2046 # three fractions, three words
python3 -m checker --claim $(jq -r '.failed, .passed, .unknown' "$OUT.json") "$OUT.worlds" >"$OUT.checked"
