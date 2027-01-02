#!/usr/bin/env bash
# Lets the machines on another server of the cluster ask the engine on this one:
# makes the engine's socket there, and passes on what comes to it over SSH.
# usage: relay-engine.sh ADDRESS | relay-engine.sh --stop ADDRESS
# The engine may start, stop and start again: a question that finds none waits.
# Needs SSH with a key to that server. --stop ends it and removes the socket there.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
STOP=
if [ "${1:-}" = --stop ]; then STOP=1; shift; fi
THERE=$USER@${1:?address}
SOCKET=/run/virtax-quantum/engine.sock
UNIT=engine-relay-${1//[^a-zA-Z0-9]/-}
sudo systemctl stop "$UNIT" 2>/dev/null || true
sudo systemctl reset-failed "$UNIT" 2>/dev/null || true # one that gave up still has the name
# The folder is root's, so a link in it leads to a socket in this user's own.
LINK="set -e; mkdir -p -m 700 ~/.engine-relay; rm -f ~/.engine-relay/engine.sock; sudo rm -f $SOCKET"
[ -n "$STOP" ] || LINK+="; sudo ln -s ~/.engine-relay/engine.sock $SOCKET; echo ~"
HOME_THERE=$(ssh -n -o BatchMode=yes "$THERE" "$LINK")
[ -z "$STOP" ] || exit 0
# Root's, since the engine's socket here is root's.
sudo systemd-run --quiet --unit "$UNIT" --property Restart=always --property RestartSec=1 \
  --property StartLimitIntervalSec=0 \
  ssh -N -i "$HOME/.ssh/id_ed25519" -o UserKnownHostsFile="$HOME/.ssh/known_hosts" -o BatchMode=yes \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=5 -o ServerAliveCountMax=3 \
  -R "$HOME_THERE/.engine-relay/engine.sock:$SOCKET" "$THERE"
for _ in $(seq 50); do
  if ssh -n -o BatchMode=yes "$THERE" 'test -S ~/.engine-relay/engine.sock'; then echo "$THERE asks the engine here"; exit 0; fi
  sleep 0.2
done
echo "no socket came up on $THERE" >&2; exit 1
