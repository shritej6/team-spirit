#!/usr/bin/env bash
# The upgrade to quantum-safe encryption is killed at each of its steps, each
# time in a copy of its own of one machine: nginx with customers connected.
# Nobody may be cut off. Two upgrades must fail: a planted one that ends a
# worker process, and the shield as it was before this test found its fault.
# Leaves NAME.json, NAME.worlds and NAME.steps in DIRECTORY.
# usage: test-upgrade.sh PATH_TO_QPU_KO DIRECTORY [PARALLEL]
# Needs the shield in shield/build and its older parts in shield/build-before.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; OUT=${2:?directory}; PARALLEL=${3:-4}
mkdir -p "$OUT"
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/shield" "$FILES/upgrade"
cp shield/*.py "$FILES/shield/"
for build in build build-before; do
  mkdir "$FILES/shield/$build"
  cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$FILES/shield/$build/"
done
cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$FILES/upgrade/"
INSTALLED=$(scripts/make-disk.sh upgrade docker.io/library/ubuntu:24.04 "$FILES" 'sh /opt/upgrade/setup.sh')
export BOOT_DISK MEMORY=512M

explore() { # now|before|cut -> its results in $OUT
  local machine
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "upgrade-$1" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  machine=$(scripts/start-machine.sh "upgrade-$1-$$" "$MODULE" demo/upgrade/program.sh "$1")
  vx machine exec "$machine" -- cat "/opt/upgrade/steps-$1" >"$OUT/$1.steps"
  python3 demo/upgrade/model.py "$OUT/$1.steps" >"$OUT/$1.models"
  # What the program says if it stops before its question.
  (sleep 15; vx machine exec "$machine" -- cat /log >"$OUT/$1.guest" 2>&1 || true) &
  scripts/explore.sh "$machine" "$OUT" "$1" --models "$OUT/$1.models" --parallel "$PARALLEL" --world-seconds 90
  jq -c 'select(.state == "failed") | .note' "$OUT/$1.worlds"
  jq -c --arg how "$1" --arg seconds "$(cat "$OUT/$1.seconds")" '{how: $how, seconds: $seconds} + .' "$OUT/$1.json"
}

expect() { # now|before|cut, condition on the totals
  jq -e --argjson n "$(jq 'length + 1' "$OUT/$1.steps")" \
    ".unknown == \"0\" and ((.worlds.passed // 0) + (.worlds.failed // 0)) == \$n and ($2)" "$OUT/$1.json" >/dev/null ||
    { echo "FAIL: $1 should have a verdict in every future, and $2" >&2; cat "$OUT/$1.guest" >&2; exit 1; }
}

explore cut; expect cut '.failed == "1/2"'
explore before; expect before '.worlds.failed > 0'
explore now; expect now '.failed == "0"'
vx disk remove "$INSTALLED" >/dev/null
echo "PASS: $(jq length "$OUT/now.steps") steps, and nobody is cut off when the upgrade is killed at any of them"
