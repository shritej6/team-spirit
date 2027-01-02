#!/usr/bin/env bash
# One instant of an upgrade, and two fates from it: the upgrade is killed, or
# the whole machine loses its power. Leaves HOW-PART.jsonl in DIRECTORY, one
# line for each machine. demo/power/summary.py judges all of them together.
# usage: test-power.sh DIRECTORY HOW[:PART/OF]... (now, before, cut, config, page, part, undo, clean)
# sleep-HOW hibernates the machine at each step instead, and lets the change end:
# demo/power/slept.py judges that. cut, config, page and part have a planted fault.
# Needs the shield in shield/build and its older parts in shield/build-before.
# PARALLEL is the number of steps at one time, 6 unless given.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
[ "$(uname -m)" = x86_64 ] || { echo "refused: starting a machine from a point crashes the Linux VM on a Mac" >&2; exit 2; }
OUT=${1:?directory}; shift
mkdir -p "$OUT"
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/shield" "$FILES/upgrade" "$FILES/power"
cp shield/*.py "$FILES/shield/"
for build in build build-before; do
  mkdir "$FILES/shield/$build"
  cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$FILES/shield/$build/"
done
cp demo/upgrade/*.py demo/upgrade/*.sh "$FILES/upgrade/"
cp demo/power/*.py demo/power/*.sh "$FILES/power/"
INSTALLED=$(scripts/cached-disk.sh power "$UBUNTU" "$FILES" \
  'sh /opt/upgrade/setup.sh && sh /opt/power/setup.sh')
DISK=$(vx disk copy "$INSTALLED" --name "power-base" --json | jq -r .id)
vx disk wait "$DISK" >/dev/null
BASE=$(vx machine create "$DISK" --name "power-base-$$" --cpus 1 --memory 512M --wait --json -- sh /opt/power/boot.sh | jq -r .id)
# The customers' program lives on after this command, on its own.
# shellcheck disable=SC2016 # $n belongs to the shell in the machine
vx machine exec "$BASE" --no-terminal -- sh -ec '
  until [ -s /run/nginx.pid ]; do sleep 0.1; done
  setsid python3 -B /opt/power/inside.py wait >/run/power/log 2>&1 </dev/null &
  n=0; until [ -e /run/power/ready ]; do sleep 0.1; n=$((n + 1)); [ $n -lt 300 ] || { cat /run/power/log; exit 1; }; done
  sync'
for what; do
  how=${what%%:*}; part=1/1; [ "$how" = "$what" ] || part=${what#*:}
  if [ "$how" = clean ]; then python3 demo/power/clean.py "$BASE" "$OUT/clean-1.jsonl"; continue; fi
  program=power.py; [ "${how#sleep-}" = "$how" ] || { program=sleep.py; how=${how#sleep-}; }
  folder=upgrade; steps=$how; case "$how" in undo) steps=now ;; config | page | part) folder=power ;; esac
  vx machine exec "$BASE" --no-terminal -- cat "/opt/$folder/steps-$steps" >"$OUT/$how.steps"
  python3 "demo/power/$program" "$OUT" "$BASE" "$how" "$OUT/$how.steps" "${part%/*}" "${part#*/}" "${PARALLEL:-6}"
done
vx machine stop "$BASE" --force --wait >/dev/null
vx machine remove "$BASE" --disks all >/dev/null
