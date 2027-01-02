#!/usr/bin/env bash
# The ordinary way to change several servers: one after the other. Upgrades the nginx in
# each MACHINE to the quantum-safe key exchange with our shield, and stops at the first
# that refuses. Nothing here puts a changed machine back when the script dies.
# That is the point: it is the control of the test. usage: switch.sh MACHINE...
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
for machine in "$@"; do
  echo "begin $machine"
  # shellcheck disable=SC2016 # for the shell in the machine
  vx machine exec "$machine" --no-terminal -- sh -c 'exec python3 -B /opt/shield/shield.py apply --pid "$(cat /run/nginx.pid)"' >&2
  echo "changed $machine"
done
echo "end"
