#!/usr/bin/env bash
# Takes one of the two servers of servers.sh away, and gives it back.
# usage: lose.sh power|cut|freeze|worker NUMBER [SECONDS]|off|on
#   power   its virtual machine is killed, as by a power cut, and started again from its disk
#   cut     its network cable is pulled, and it runs on
#   freeze  it stands still with its memory, as a computer that hangs, and then runs on
#   worker  only Virtax's worker program on it stands still. Its machines run on. To lose a
#           server in the middle of a change: worker 1 off once its copies are safe (saved, and
#           let go by the old server), wait for the decision, power 1 20
# SECONDS is how long it stays away, 20 when left out. It then waits until the server is
# healthy again, and prints a line of JSON: when Virtax called it dead (null if it never
# did), when it was given back and when it was healthy, in seconds from the loss.
# off and on do one half each, for a test that works in between. on waits for a healthy
# server too. Only processes and links that servers.sh made are touched.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
HERE=$(cd "$(dirname "$0")" && pwd)
KIND=$1 NUMBER=$2 HOW=${3:-20} DIR=$HOME/virtax-change CARD=ts-move$2
case $KIND in power | cut | freeze | worker) ;; *) echo "no $KIND here" >&2; exit 2 ;; esac
case $NUMBER in 0 | 1) ;; *) echo "there are the servers 0 and 1" >&2; exit 2 ;; esac

pid() { # of that server, and of no other program that got its number later
  local pid; pid=$(cat "$DIR/server-$NUMBER.pid")
  grep -qz "^server-$NUMBER\$" "/proc/$pid/cmdline" 2>/dev/null || { echo "server $NUMBER does not run" >&2; return 1; }
  echo "$pid"
}

worker() { # STOP|CONT, and the state that it has then: a signal is obeyed a moment later
  # shellcheck disable=SC2016 # expanded on the server
  ssh -n -o BatchMode=yes "ubuntu@192.168.77.2$NUMBER" "$(printf 'signal=%s state=%q; ' "$1" "$2")"'
    pid=$(systemctl show -P MainPID virtax-worker); [ "$pid" != 0 ] && sudo kill -s "$signal" "$pid" || exit 1
    for _ in $(seq 50); do [[ "$(ps -o stat= -p "$pid")" != $state ]] || exit 0; sleep 0.05; done; exit 1' ||
    { echo "the worker of server $NUMBER did not obey $1" >&2; return 1; }
}

off() {
  local pid; pid=$(pid)
  case $KIND in
  power) kill -KILL "$pid"; while [ -e "/proc/$pid" ]; do sleep 0.05; done ;;
  cut) sudo ip link set "$CARD" down ;;
  freeze) kill -STOP "$pid" ;;
  worker) worker STOP 'T*' ;;
  esac
}

on() {
  case $KIND in
  power) "$HERE/servers.sh" start "$NUMBER" ;;
  cut) sudo ip link set "$CARD" up ;;
  freeze) kill -CONT "$(pid)" ;;
  worker) worker CONT '[!T]*' ;;
  esac
}

now() { # milliseconds since the start of this computer: the time of day was once set back during a test
  local up; read -r up _ </proc/uptime; echo "$((10#${up/./} * 10))"
}
health() { timeout 5 vx node list --json | jq -r --arg n "worker-$NUMBER" '[.. | objects | select(.name? == $n and .health?)][0].health'; }

case $HOW in
off) off; exit ;;
on) on; exec "$HERE/servers.sh" healthy "$NUMBER" 180 ;;
*[!0-9]*) echo "$HOW is not a number of seconds" >&2; exit 2 ;;
esac
START=$(now) DEAD=null
off
while [ $(($(now) - START)) -lt $((HOW * 1000)) ]; do
  if [ "$DEAD" = null ] && [ "$(health)" = dead ]; then DEAD=$(($(now) - START)); fi
  sleep 0.2
done
BACK=$(($(now) - START))
on
"$HERE/servers.sh" healthy "$NUMBER" 180
jq -nc --arg kind "$KIND" --argjson server "$NUMBER" --argjson dead "$DEAD" --argjson back "$BACK" --argjson healthy $(($(now) - START)) \
  '{kind: $kind, server: $server, dead: (if $dead then $dead / 1000 else null end), back: ($back / 1000), healthy: ($healthy / 1000)}'
