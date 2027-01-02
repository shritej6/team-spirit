#!/usr/bin/env bash
# Brings the second server back into the cluster after it was restarted: the
# private link, Docker's rule, its Virtax services, and the way to our engine.
# For a cluster of install-two-servers.sh. Waits up to 60 tries for a healthy server.
# usage: rejoin-server.sh ADDRESS
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/host.sh
SECOND=$1
# Runs the script that it reads on the other server.
there() { ssh -o BatchMode=yes -o ConnectTimeout=3 "$USER@$SECOND" bash -s; }
for ((i = 0; ; i++)); do
  ! there <<<true 2>/dev/null || break
  [ "$i" -lt 30 ] || { echo "$SECOND does not answer" >&2; exit 1; }
  sleep 1
done
find_route "$SECOND"
KEY=$(sudo cat /etc/ts-link/key | wg pubkey)
{ declare -f link_up let_docker_forward; cat <<T; } | there
set -e
link_up $PEER $KEY $FIRST $CONTROL
sudo iptables -C DOCKER-USER -s 10.64.0.0/10 -o $CARD -j ACCEPT 2>/dev/null || let_docker_forward $CARD
sudo systemctl restart --no-block virtax-storage virtax-worker
T
scripts/relay-engine.sh "$SECOND"
for _ in $(seq 60); do
  if vx node list --json | jq -e --arg at "$SECOND" '.members[] | select(.at == $at) | .health == "alive"' >/dev/null; then
    echo "$SECOND is back"; exit 0
  fi
  sleep 1
done
echo "$SECOND did not come back" >&2; exit 1
