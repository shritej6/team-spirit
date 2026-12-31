#!/usr/bin/env bash
# Starts a machine that holds a program and the quantum driver, and prints its
# id. The program begins once the file /go is made in the machine.
# usage: start-machine.sh NAME PATH_TO_QPU_KO PROGRAM [ARGUMENT]
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
NAME=${1:?name}; MODULE=${2:?driver}; PROGRAM=${3:?program}; ARGUMENT=${4:-}

put() { # machine, file here, file there
  local text; text=$(base64 <"$2" | tr -d '\n')
  local i; for ((i = 0; i < ${#text}; i += 60000)); do
    # shellcheck disable=SC2016 # $1 and $2 belong to the shell in the machine
    vx machine exec "$1" -- sh -c 'printf %s "$1" >>"$2.b64"' x "${text:i:60000}" "$3"
  done
  # shellcheck disable=SC2016
  vx machine exec "$1" -- sh -ec 'base64 -d "$1.b64" >"$1"; rm "$1.b64"' x "$3"
}

ARCH=$(vx node list --json | jq -r '[.. | .architecture? // empty] | map(select(. != "")) | first')
DISK=$(vx disk from-image docker.io/library/busybox:1.37 --architecture "$ARCH" --name "$NAME" --json | jq -r .id)
vx disk wait "$DISK" >/dev/null
# shellcheck disable=SC2016
MACHINE=$(vx machine create "$DISK" --name "$NAME" --cpus 1 --memory 128M --wait --json -- \
  sh -c 'until [ -e /go ]; do sleep 0.05; done; sh /program "$1" 2>/log; sleep 3600' x "$ARGUMENT" | jq -r .id)
echo "$MACHINE"
put "$MACHINE" "$MODULE" /qpu.ko
put "$MACHINE" "$PROGRAM" /program
vx machine exec "$MACHINE" -- sh -ec 'insmod /qpu.ko; test -c /dev/qpu0 || { echo "no /dev/qpu0" >&2; exit 1; }'
