#!/usr/bin/env bash
# A Valkey cluster of six nodes in one machine. It is copied after a primary
# failed and before the election, once for each set of links that may break.
# Valkey is a database in memory. Needs a cluster on x86-64 with our monitor.
# valkey-restart.sh does the same cases without Virtax.
# usage: test-valkey.sh PATH_TO_QPU_KO DIRECTORY WORLDS PARALLEL
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=${1:?driver}; OUT=${2:?directory}; WORLDS=${3:?worlds}; PARALLEL=${4:?parallel}
mkdir -p "$OUT"
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/valkey"
cp demo/valkey/*.py demo/qpu.py "$FILES/valkey/"
# 20 links, and each of them breaks with a chance of 1/100.
python3 -c 'import json; print(json.dumps({"links": ["1/100"] * 20}))' >"$OUT/models.json"
INSTALLED=$(scripts/make-disk.sh valkey "$VALKEY" "$FILES" \
  'apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y -qq python3 iptables >/dev/null')
export BOOT_DISK MEMORY=512M

explore() { # ignore|draw WORLDS
  local machine
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "valkey-$1" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  machine=$(scripts/start-machine.sh "valkey-$1-$$" "$MODULE" demo/valkey/program.sh "$1")
  # What the program says if it stops before its question.
  (sleep 50; vx machine exec "$machine" -- cat /log >"$OUT/$1.guest" 2>&1 || true) &
  scripts/cpu-seconds.sh "$OUT/$1-cost.json" scripts/explore.sh "$machine" "$OUT" "$1" \
    --models "$OUT/models.json" --worlds "$2" --parallel "$PARALLEL" --world-seconds 60 ||
    { cat "$OUT/$1.log" >&2; exit 1; }
  jq -c 'select(.state != "running") | [.world, .answer, .state, .note]' "$OUT/$1.worlds"
  cat "$OUT/$1.json" "$OUT/$1-cost.json"
}
explore ignore 20 # nothing is cut: a copy alone must not disturb the cluster
jq -e '.failed == "0" and .worlds.passed == 20' "$OUT/ignore.json" >/dev/null ||
  { echo "FAIL: 20 copies with no link cut must all heal" >&2; cat "$OUT/ignore.guest" >&2; exit 1; }
explore draw "$WORLDS"
scripts/all-ended.sh "$OUT/draw.json" "$WORLDS" || { cat "$OUT/draw.guest" >&2; exit 1; }
vx disk remove "$INSTALLED" >/dev/null
