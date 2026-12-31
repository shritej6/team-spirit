#!/usr/bin/env bash
# Makes a boot disk that holds Python, NVIDIA's cudaq-qec 0.9.1 and the two-shot
# program, and prints its id. Only the machine that installs it has a network.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
P=nvidia-install-$$
NET=$(vx network create --name "$P" --json | jq -r .id)
DISK=$(vx disk from-image docker.io/library/python:3.13-slim --architecture x86-64 --name nvidia --json | jq -r .id)
vx disk wait "$DISK" >/dev/null
M=$(vx machine create "$DISK" --name "$P" --cpus 4 --memory 4G --net "eth0=$NET" --egress eth0=all --wait --json -- sleep 1800 | jq -r .id)
# shellcheck disable=SC2016 # $1 and $2 belong to the shell in the machine
put() { vx machine exec "$M" -- sh -ec 'mkdir -p /opt/nvidia; printf %s "$1" | base64 -d >"$2"' x "$(base64 <"$1" | tr -d '\n')" "/opt/nvidia/$2"; }
put repro/cudaq-qec-1010/reproduce.py reproduce.py
put repro/cudaq-qec-1010/requirements.txt requirements.txt
put demo/nvidia/two_shots.py two_shots.py
# /tmp is in the machine's memory, and too small to unpack this in.
vx machine exec "$M" -- env TMPDIR=/opt pip install -q --no-cache-dir --root-user-action ignore -r /opt/nvidia/requirements.txt >&2
# Fails here, not in a thousand worlds, when the bug does not show.
vx machine exec "$M" -- python3 /opt/nvidia/reproduce.py --shots 0 >&2
vx machine exec "$M" -- sh -c 'df -h / | tail -1; sync' >&2
vx machine stop "$M" --wait >/dev/null
vx machine remove "$M" >/dev/null
vx network remove "$NET" >/dev/null
echo "$DISK"
