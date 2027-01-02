#!/usr/bin/env bash
# Makes a boot disk from an image, with FOLDER's files in /opt and what
# COMMAND installs, and prints its id. Only the machine that does this has a
# network. If it fails or is stopped, nothing of it stays. Needs an x86-64 cluster.
# usage: make-disk.sh NAME IMAGE FOLDER COMMAND
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
NAME=${1:?name}; IMAGE=${2:?image}; FOLDER=${3:?folder}; COMMAND=${4:?command}
P=$NAME-install-$$
at_end() { rm -f "$FILES"; }
FILES=$(mktemp)
tar -C "$FOLDER" -czf "$FILES" .
NET=$(vx network create --name "$P" "${MINE[@]}" --json | jq -r .id)
DISK=$(vx disk from-image "$IMAGE" --architecture x86-64 --name "$NAME" "${MINE[@]}" --json | jq -r .id)
vx disk wait "$DISK" >/dev/null
M=$(vx machine create "$DISK" --name "$P" "${MINE[@]}" --cpus 4 --memory 4G --net "eth0=$NET" --egress eth0=all --wait --json -- sleep 1800 | jq -r .id)
vx machine fs write "$M" /opt/files.tgz --input "$FILES" >/dev/null
vx machine exec "$M" -- sh -ec 'tar -xzf /opt/files.tgz -C /opt; rm /opt/files.tgz' >&2
vx machine exec "$M" -- sh -ec "$COMMAND" >&2
# What was written must be on the disk before the machine stops.
vx machine exec "$M" -- sync
vx machine stop "$M" --wait >/dev/null
vx machine remove "$M" >/dev/null
vx network remove "$NET" >/dev/null
echo "$DISK"
