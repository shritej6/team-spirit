#!/usr/bin/env bash
# Asks each server of the site which key exchange it chooses, from a machine in another
# network that calls the public address, as a customer does. X25519MLKEM768 is the new one.
# usage: CUSTOMER=MACHINE check.sh [NAME=MACHINE=HOST:PORT...]       without any, those in $SERVERS
set -euo pipefail
[ -n "${CUSTOMER:-}" ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
[ $# -gt 0 ] || read -ra SERVERS <<<"${SERVERS:?}"
ASK='import sys; sys.path.insert(0, "/opt/shield"); import probe
host, port = sys.argv[1].rsplit(":", 1)
print(probe.ask((host, int(port)), list(probe.GROUPS), [probe.NEW, "X25519"], timeout=30)[0])'
for server in "${@:-${SERVERS[@]}}"; do
  IFS='=' read -r name machine where <<<"$server"
  printf '%s  %s  %s\n' "$name" "$machine" "$(vx machine exec "$CUSTOMER" --no-terminal -- \
    python3 -B -c "$ASK" "$where")"
done
