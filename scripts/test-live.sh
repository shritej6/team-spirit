#!/usr/bin/env bash
# Rehearses the upgrade to quantum-safe encryption on a live nginx, and compares
# that with a fresh start from the same disk, for each STATE of demo/live/states.py.
# STATE can have a planted fault behind it: STATE:cut, STATE:reload, STATE:worker.
# usage: test-live.sh PATH_TO_QPU_KO DIRECTORY STATE...
# Needs an x86-64 cluster that can fork, and both versions of the shield, as
# scripts/test-same-state.sh does. DIRECTORY gets the packages of the disk and the result
# of each state. demo/live/summary.py decides at the end whether all is right.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; OUT=${2:?directory}; shift 2
mkdir -p "$OUT"
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT

make_live_disk() { # the disk of demo/upgrade, with demo/live and older packages
  local installed net machine
  installed=$(scripts/upgrade-disk.sh)
  DISK=$(vx disk copy "$installed" --name "live-$$" --json | jq -r .id)
  vx disk wait "$DISK" >/dev/null
  net=$(vx network create --name "live-install-$$" --json | jq -r .id)
  machine=$(vx machine create "$DISK" --name "live-install-$$" --cpus 4 --memory 2G --net "eth0=$net" \
    --egress eth0=all --wait --json -- sleep 1800 | jq -r .id)
  mkdir "$TMP/live"; cp demo/live/*.py demo/live/*.sh "$MODULE" "$TMP/live/"
  tar -C "$TMP" -czf "$TMP/live.tgz" live
  vx machine fs write "$machine" /opt/live.tgz --input "$TMP/live.tgz" >/dev/null
  vx machine exec "$machine" -- sh -ec 'cd /opt; tar -xzf live.tgz; rm live.tgz; sh live/setup.sh; sync' >&2
  vx machine exec "$machine" -- cat /opt/live/installed /opt/live/updates >"$OUT/packages.txt"
  vx machine stop "$machine" --wait >/dev/null
  vx machine remove "$machine" >/dev/null
  vx network remove "$net" >/dev/null
}

make_live_disk
cat "$OUT/packages.txt"
WORST=0
for one in "$@"; do
  state=${one%%:*}; plant=${one#"$state"}; words=()
  case ${plant#:} in
    '') ;;
    cut) words=(--how cut) ;;
    *) words=(--then "${plant#:}") ;;
  esac
  folder=$OUT; [ -z "$plant" ] || folder=$OUT/planted-${plant#:}
  python3 -B demo/live/live.py "$state" "$folder" --disk "$DISK" ${words[@]+"${words[@]}"} || {
    WORST=1
    if command -v journalctl >/dev/null; then scripts/virtax-log.sh journal >&2 || true; fi # now: later it is gone
  }
done
vx disk remove "$DISK" >/dev/null
[ "$WORST" = 0 ] || { echo "FAIL: not every state could be tried" >&2; exit 1; }
python3 -B demo/live/summary.py check "$OUT"
