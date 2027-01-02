#!/usr/bin/env bash
# One instant of Ubuntu's own update of libc, OpenSSL and nginx on a running web
# server, and its fates: apt is killed, the power goes, or the update goes on.
# The machine is saved at that instant, and each fate gets a copy of it.
# Leaves HOW-PART.jsonl in DIRECTORY, one line for each machine.
# demo/packages/together.py judges all of them together.
# usage: test-packages.sh DIRECTORY HOW:MOST[:PART/OF]... (apt, unsafe, module, module-unsafe, config, page, status)
# MOST is how many steps are held, over all parts. PARALLEL: machines at one time, 8 unless given.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
[ "$(uname -m)" = x86_64 ] || { echo "refused: starting a machine from a point crashes the Linux VM on a Mac" >&2; exit 2; }
OUT=${1:?directory}; shift
mkdir -p "$OUT"
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/shield"
cp shield/*.py "$FILES/shield/"
for part in upgrade live power packages; do
  mkdir "$FILES/$part"
  cp "demo/$part/"*.py "demo/$part/"*.sh "$FILES/$part/"
done
cp demo/packages/boot.sh "$FILES/power/boot.sh" # power.py starts a machine from a disk with this one
INSTALLED=$(scripts/cached-disk.sh packages "$UBUNTU" "$FILES" 'sh /opt/packages/setup.sh')
DISK=$(vx disk copy "$INSTALLED" --name "packages-base-$$" --json | jq -r .id)
vx disk wait "$DISK" >/dev/null
BASE=$(vx machine create "$DISK" --name "packages-base-$$" --cpus 1 --memory 512M --wait --json -- sh /opt/power/boot.sh | jq -r .id)
# The customers' program lives on after this command, on its own.
# shellcheck disable=SC2016 # $n belongs to the shell in the machine
vx machine exec "$BASE" --no-terminal -- sh -ec '
  until [ -s /run/nginx.pid ]; do sleep 0.1; done
  setsid python3 -B /opt/packages/guest.py wait >/run/power/log 2>&1 </dev/null &
  n=0; until [ -e /run/power/ready ]; do sleep 0.1; n=$((n + 1)); [ $n -lt 600 ] || { cat /run/power/log; exit 1; }; done
  sync'
# shellcheck disable=SC2016 # these names belong to the shell in the machine
vx machine exec "$BASE" --no-terminal -- sh -c 'cd /opt/packages; cat dpkg; echo "before:"; cat installed
  echo "after:"; cat newest; echo "the container image says to dpkg:"; cat container-setting
  echo "the disk:"; grep " / " /proc/mounts; uname -r' | tee "$OUT/packages.txt"
for what; do
  IFS=: read -r how most part <<<"$what:1/1"; part=${part%%:*}
  python3 demo/packages/packages.py "$OUT" "$BASE" "$how" "$most" "${part%/*}" "${part#*/}" "${PARALLEL:-8}"
done
vx machine stop "$BASE" --force --wait >/dev/null
vx machine remove "$BASE" --disks all >/dev/null
