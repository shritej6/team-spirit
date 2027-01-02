#!/usr/bin/env bash
# The older and the fixed upgrade to quantum-safe encryption, both tried on
# copies of one running machine that is saved once. First two controls and one
# step of each version, then every step. Each future says what it found in its
# machine: demo/same/summary.py compares them, with each other and with a machine
# that was started anew. Leaves same-state-first.json and same-state.json, and the
# records of each run, in DIRECTORY.
# usage: test-same-state.sh PATH_TO_QPU_KO DIRECTORY [PARALLEL]
# Needs the shield in shield/build and its older parts in shield/build-before, and a
# cluster on x86-64 with our monitor.
# LINK is a web address of this run, for the summaries.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; OUT=${2:?directory}; PARALLEL=${3:-4}
mkdir -p "$OUT"
INSTALLED=$(scripts/upgrade-disk.sh)
export BOOT_DISK MEMORY=512M

explore() { # all|first|fresh, how many at once -> its results in $OUT
  local machine steps
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "same-$1" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  machine=$(scripts/start-machine.sh "same-$1-$$" "$MODULE" demo/same/program.sh "$1")
  for steps in before now; do vx machine exec "$machine" -- cat "/opt/upgrade/steps-$steps" >"$OUT/$steps.steps"; done
  python3 demo/same/futures.py "$OUT/before.steps" "$OUT/now.steps" "$1" "$OUT/$1.plan" "$OUT/$1.models"
  # What the program says if it stops before its question.
  (sleep 20; vx machine exec "$machine" -- cat /log >"$OUT/$1.guest" 2>&1 || true) &
  scripts/explore.sh "$machine" "$OUT" "$1" --models "$OUT/$1.models" --parallel "$2" --world-seconds 90 ||
    { wait; cat "$OUT/$1.guest" >&2; exit 1; }
  jq -c --arg run "$1" --arg seconds "$(cat "$OUT/$1.seconds")" '{run: $run, seconds: $seconds} + .' "$OUT/$1.json"
}

judge() { # run, how many at once, file
  python3 demo/same/summary.py "$OUT" "$1" "$2" ${LINK:+"$LINK"} >"$OUT/$3" ||
    { cat "$OUT/$3" "$OUT/$1.guest" >&2; echo "FAIL: $1 did not show one common state" >&2; exit 1; }
  jq -c '{versions, saved, matched: .matched_steps.counts, checks: (.checks | map_values(.state))}' "$OUT/$3"
}

explore fresh 1
explore first 2; judge first 2 same-state-first.json
explore all "$PARALLEL"; judge all "$PARALLEL" same-state.json
vx disk remove "$INSTALLED" >/dev/null
echo "PASS: both versions were tried on copies of one saved running machine"
