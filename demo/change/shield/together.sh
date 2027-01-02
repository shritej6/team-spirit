#!/usr/bin/env bash
# The same upgrade as switch.sh, as one change of all machines: all of them or none.
# The work is done on copies that nobody outside can reach, and `commit` puts all copies
# in the place of their machines at once. The last line says how it ended.
# Exit code: 0 done, 1 cancelled, 2 not known yet. usage: together.sh KEY MACHINE...
# The same KEY finds the same change again, also when this script was killed.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
KEY=$1; shift
shown() { echo "\$ $*" >&2; "$@"; } # a command, written down before it runs
ID=$(shown vx change begin "$@" --key "$KEY" --json | jq -er .id)
echo "change $ID"
for machine in "$@"; do
  echo "begin $machine"
  # shellcheck disable=SC2016 # for the shell in the machine
  shown vx change exec "$ID" "$machine" -- sh -c 'exec python3 -B /opt/shield/shield.py apply --pid "$(cat /run/nginx.pid)"' >&2 || {
    shown vx change abort "$ID" >&2 || exit 2
    echo "cancelled"; exit 1
  }
  echo "changed $machine"
done
code=0; shown vx change commit "$ID" >&2 || code=$?
case $code in
  0) echo "done" ;;
  1) echo "cancelled" ;;
  *) echo "not known yet"; code=2 ;;
esac
exit "$code"
