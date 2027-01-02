#!/usr/bin/env bash
# Starts a machine that holds a program and the quantum driver, and prints its
# id. The program begins once the file /go is made in the machine.
# usage: start-machine.sh NAME PATH_TO_QPU_KO PROGRAM [ARGUMENT]
# BOOT_DISK is a disk to start from in place of a new one of BusyBox, and is
# the machine's from then on. MEMORY is the machine's, 128M unless given.
# If it fails or is stopped, what it made is removed. Without the patched monitor
# there is no /dev/qpu0, and that is a failure.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
. scripts/made.sh
NAME=${1:?name}; MODULE=${2:?driver}; PROGRAM=${3:?program}; ARGUMENT=${4:-}

[ -f "$MODULE" ] || { echo "there is no driver at $MODULE" >&2; exit 2; }
[ -f "$PROGRAM" ] || { echo "there is no program at $PROGRAM" >&2; exit 2; }

put() { # machine, file here, file there
  # An argument of a command has a limit in length, so the file goes over in pieces.
  local text; text=$(base64 <"$2" | tr -d '\n')
  local i; for ((i = 0; i < ${#text}; i += 60000)); do
    # shellcheck disable=SC2016 # $1 and $2 belong to the shell in the machine
    vx machine exec "$1" -- sh -c 'printf %s "$1" >>"$2.b64"' x "${text:i:60000}" "$3"
  done
  # shellcheck disable=SC2016
  vx machine exec "$1" -- sh -ec 'base64 -d "$1.b64" >"$1"; rm "$1.b64"' x "$3"
}

DISK=${BOOT_DISK:-}
if [ -z "$DISK" ]; then
  ARCH=$(vx node list --json | jq -r '[.. | .architecture? // empty] | map(select(. != "")) | first')
  DISK=$(vx disk from-image "$BUSYBOX" --architecture "$ARCH" --name "$NAME" "${MINE[@]}" --json | jq -r .id)
  vx disk wait "$DISK" >/dev/null
fi
# The disk is quiet before the program asks anything: what was written is on it,
# and ext4 no longer readies a new disk's tables behind the program's back. If not,
# every copy writes the same again, and a machine that used its disk cannot be put
# back to its start.
# shellcheck disable=SC2016
MACHINE=$(vx machine create "$DISK" --name "$NAME" "${MINE[@]}" --cpus 1 --memory "${MEMORY:-128M}" --wait --json -- \
  sh -c 'until [ -e /go ]; do sleep 0.05; done
    { mount -o remount,noatime,noinit_itable / || true; sync; sh /program "$1"; } 2>/log; sleep 3600' x "$ARGUMENT" | jq -r .id)
echo "$MACHINE"
put "$MACHINE" "$MODULE" /qpu.ko
put "$MACHINE" "$PROGRAM" /program
# Debian's small images have no insmod, so Python makes the same system call.
vx machine exec "$MACHINE" -- sh -ec 'if command -v insmod >/dev/null; then insmod /qpu.ko; else python3 -c "
import ctypes, os
call = {\"x86_64\": 313, \"aarch64\": 273}[os.uname().machine]
libc = ctypes.CDLL(None, use_errno=True)
if libc.syscall(call, os.open(\"/qpu.ko\", os.O_RDONLY), b\"\", 0):
    raise SystemExit(os.strerror(ctypes.get_errno()))"
  fi; test -c /dev/qpu0 || { echo "no /dev/qpu0" >&2; exit 1; }'
