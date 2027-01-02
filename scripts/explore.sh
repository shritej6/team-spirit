#!/usr/bin/env bash
# Runs the futures of a machine from start-machine.sh: starts the engine, lets
# the program begin, waits. Leaves NAME.db (the ledger), NAME.json (the totals),
# NAME.worlds (one record a line), NAME.log and NAME.seconds in DIRECTORY, and
# has the independent checker recalculate the totals. If it fails or is stopped,
# so is the engine. The run's machines stay then, unless the script that called
# this one removes them: NAME.db says how far it came.
# A future, also called a world, is one copy of the machine with its own random
# answers. Needs a cluster on x86-64 with our monitor, and sudo.
# usage: explore.sh MACHINE DIRECTORY NAME [ENGINE_OPTION...]
# MACHINE can be several, "ID ID": a group whose worlds are split together.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
read -ra MACHINES <<<"${1:?machine}"; OUT=${2:?directory}/${3:?name}; shift 3
[ "$(uname -m)" = x86_64 ] || { echo "refused: starting a machine from a point crashes the Linux VM on a Mac" >&2; exit 2; }
ENGINE=
at_end() {
  stop_engine; rm -f "$OUT.pid"
  [ "$1" = 0 ] || [ -z "$MADE_HERE" ] || [ ! -e "$OUT.db" ] || echo "to remove the machines and points of this run:" \
    "sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger $OUT.db" >&2
}
# True while the engine runs.
running() { [ -n "$ENGINE" ] && [ -n "$(jobs -rp)" ]; }
stop_engine() { # as Ctrl-C does, so that it notes why it stopped. Its ledger is whole either way
  local i signal
  # Wait until sudo has started the engine, and its process id is in the file.
  for ((i = 0; i < 50; i++)); do running && [ ! -s "$OUT.pid" ] || break; sleep 0.1; done
  for signal in INT KILL; do
    running || return 0
    sudo kill "-$signal" "$(cat "$OUT.pid")"
    for ((i = 0; i < 300; i++)); do running || return 0; sleep 0.1; done
  done
}

rm -f "$OUT.pid"
sudo true # asks for a password now, if at all: the engine cannot, in the background
START=$(date +%s%N)
# A job of its own: Ctrl-C reaches it through stop_engine alone, and is not ignored.
set -m
# shellcheck disable=SC2016,SC2024 # $1 is the inner shell's; the results are to be this user's files
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY sh -c 'echo $$ >"$1"; shift; exec "$@"' sh "$OUT.pid" \
  python3 -m engine explore --ledger "$OUT.db" "${MACHINES[@]/#/--machine=}" "$@" >"$OUT.json" 2>"$OUT.log" </dev/null &
ENGINE=$!
set +m
# The program in each machine waits for this file. Now it may begin.
for MACHINE in "${MACHINES[@]}"; do vx machine exec "$MACHINE" -- touch /go; done
wait "$ENGINE" || { tail -40 "$OUT.log" >&2; exit 1; }
awk -v ns=$(($(date +%s%N) - START)) 'BEGIN { printf "%.1f\n", ns / 1e9 }' >"$OUT.seconds"
# A run stopped by its limit has kept its points, to go on from. Not here.
python3 -m engine export --ledger "$OUT.db" >"$OUT.worlds"
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$OUT.db"
grep -E ' (WARNING|ERROR) ' "$OUT.log" | tail -20 >&2 || true
# shellcheck disable=SC2046 # three fractions, three words
python3 -m checker --claim $(jq -r '.failed, .passed, .unknown' "$OUT.json") "$OUT.worlds" >"$OUT.checked"
