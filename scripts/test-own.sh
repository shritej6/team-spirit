#!/usr/bin/env bash
# A program of your own in real Virtax machines: one machine for each of its
# futures. Then the same program runs here without Virtax, and both ways must
# have the same futures, with the same chances, verdicts and notes.
# usage: test-own.sh PATH_TO_QPU_KO DIRECTORY [FOLDER ARGUMENT...]
# FOLDER holds program.sh and models.json, see docs/OWN_PROGRAM.md. Without it,
# demo/own before and now. IMAGE and INSTALL can change what is on the disk.
# DIRECTORY gets for each argument the records of both ways, and the run in the
# form that app.reduce and app.lineage read, in run-ARGUMENT.
# Needs a cluster on x86-64 with our monitor.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=${1:?driver}; OUT=${2:?directory}; shift 2
[ $# -gt 0 ] || set -- demo/own before now
FOLDER=$1; shift
[ $# -gt 0 ] || { echo "usage: test-own.sh PATH_TO_QPU_KO DIRECTORY [FOLDER ARGUMENT...]" >&2; exit 2; }
PARALLEL=${PARALLEL:-4}
mkdir -p "$OUT"
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/own"
cp -R "$FOLDER/." "$FILES/own"
rm -rf "$FILES/own/tests" "$FILES/own/__pycache__"
cp demo/qpu.py "$FILES/own/"
INSTALLED=$(scripts/cached-disk.sh own "${IMAGE:-$PYTHON_SLIM}" "$FILES" "${INSTALL:-true}")
export BOOT_DISK MEMORY=${MEMORY:-256M}

in_machines() { # argument -> ARGUMENT.worlds and run-ARGUMENT
  local machine began
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "own-$1-$$" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  began=$(date +%s)
  machine=$(scripts/start-machine.sh "own-$1-$$" "$MODULE" "$FOLDER/program.sh" "$1")
  scripts/explore.sh "$machine" "$OUT" "$1" --models "$FOLDER/models.json" \
    --worlds 1000 --parallel "$PARALLEL" --world-seconds 60
  mkdir -p "$OUT/run-$1"
  python3 - "$OUT/$1.db" "$OUT/run-$1/run.db" <<'PYTHON' # whole, also when the ledger still has side files
import sqlite3, sys
old, new = map(sqlite3.connect, sys.argv[1:])
old.backup(new)
new.execute("PRAGMA journal_mode = DELETE")
PYTHON
  jq -n --arg program "$(basename "$FOLDER")-$1" --argjson began "$began" --argjson ended "$(date +%s)" \
    --argjson parallel "$PARALLEL" --argjson worlds "$(jq '(.worlds.passed // 0) + (.worlds.failed // 0)' "$OUT/$1.json")" \
    '{$program, title: $program, question: "", exact: "", $worlds, $parallel, $began, $ended, failed_to_run: false}' \
    >"$OUT/run-$1/about.json"
}

here() { # argument -> ARGUMENT.laptop. Exit code 1 only says that a future failed
  python3 demo/own/laptop.py "$FOLDER" "$1" --out "$OUT/$1.laptop" || [ $? = 1 ]
}

for ARGUMENT; do
  in_machines "$ARGUMENT"
  cat "$OUT/$ARGUMENT.json"
  here "$ARGUMENT"
  python3 demo/own/laptop.py --same "$OUT/$ARGUMENT.laptop" "$OUT/$ARGUMENT.worlds" | tee "$OUT/$ARGUMENT.same" ||
    { echo "FAIL: $ARGUMENT is not the same with and without Virtax" >&2; exit 1; }
done
echo "PASS: every future ends the same in a Virtax machine and without one"
