#!/usr/bin/env bash
# Loads a built driver in a fresh Virtax machine, checks that Linux registered
# it, and unloads it. A damaged copy of the driver must be refused.
# Starts no machine from a point, so it also works on the cluster of a Mac.
# Removes its machine and disk at the end.
# usage: test-driver.sh PATH_TO_QPU_KO
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
MODULE=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
P="${PREFIX:-quantum-ready}-driver-$$"
M=""
cleanup() {
  [ -n "$M" ] || return 0
  vx machine stop "$M" --wait >/dev/null 2>&1 || true
  vx machine remove "$M" --disks all >/dev/null || echo "left over: $M" >&2
}
trap cleanup EXIT

ARCH=$(vx node list --json | jq -r '[.. | .architecture? // empty] | map(select(. != "")) | first')
DISK=$(vx disk from-image "$BUSYBOX" --architecture "$ARCH" --name "$P" --json | jq -r .id)
vx disk wait "$DISK" >/dev/null
M=$(vx machine create "$DISK" --name "$P" --cpus 1 --memory 256M --wait --json -- sleep 600 | jq -r .id)
# An argument of a command has a limit in length, so the file goes over in pieces.
ENCODED=$(base64 <"$MODULE" | tr -d '\n')
for ((i = 0; i < ${#ENCODED}; i += 60000)); do
  # shellcheck disable=SC2016 # $1 belongs to the shell in the machine
  vx machine exec "$M" -- sh -c 'printf %s "$1" >>/tmp/qpu.b64' x "${ENCODED:i:60000}"
done
# shellcheck disable=SC2016
vx machine exec "$M" -- sh -ec '
  base64 -d /tmp/qpu.b64 >/tmp/qpu.ko
  head -c 2000 /tmp/qpu.ko >/tmp/damaged.ko
  if insmod /tmp/damaged.ko 2>/dev/null; then echo "FAIL: a damaged driver was accepted"; exit 1; fi
  insmod /tmp/qpu.ko
  grep "^qpu " /proc/modules
  test -d /sys/bus/virtio/drivers/qpu || { echo "FAIL: not registered on the virtio bus"; exit 1; }
  rmmod qpu
  if grep -q "^qpu " /proc/modules; then echo "FAIL: still loaded"; exit 1; fi'
echo "PASS: loaded, registered and unloaded on $ARCH"
