#!/usr/bin/env bash
# The shortest proof that the parts of our change work together, on a cluster that runs our
# programs: two machines are changed and committed, and both are new. Then again, and given
# up, and both are as they were. A number that is only in memory must stay the same.
# It kills nothing: scripts/test-change.sh does that.
# usage: smoke-change.sh [WORKER WORKER], the worker of each machine, for a cluster of several
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
WORKERS=("$@")
NAME=smoke-change-$$ MACHINES=() NET="" CHANGE=""
at_end() {
  local code=$? machine
  # A machine of an open change cannot be removed. One that is over says no, and that is fine.
  [ -z "$CHANGE" ] || vx change abort "$CHANGE" >/dev/null 2>&1 || true
  for machine in "${MACHINES[@]}"; do
    vx machine stop "$machine" --wait >/dev/null 2>&1 || true
    vx machine remove "$machine" --disks all >/dev/null || echo "left over: $machine" >&2
  done
  [ -z "$NET" ] || vx network remove "$NET" >/dev/null || echo "left over: $NET" >&2
  exit "$code"
}
trap at_end EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

# Each machine keeps the number of its life in memory alone, and writes it again and again.
# shellcheck disable=SC2016 # for the shell in the machine
LIFE='rm -f /life; echo old >/side; L=$(cat /proc/sys/kernel/random/uuid); while :; do echo "$L" >/now; mv /now /life; sleep 0.2; done'
inside() { vx machine exec "$1" -- cat "$2"; }
both() { # file, what it must hold in each machine
  local machine
  for machine in "${MACHINES[@]}"; do
    [ "$(inside "$machine" "$1")" = "$2" ] || fail "$1 of $machine is not $2"
  done
}
lives() { local machine; for machine in "${MACHINES[@]}"; do inside "$machine" /life; done; }
# What others know a machine by: its id, its name, and its nets with their addresses, as the
# cluster says it. Then the address that the machine itself has. Without an address it fails,
# so that two empty answers are never taken for the same address.
known() {
  local machine
  for machine in "${MACHINES[@]}"; do
    vx machine get "$machine" --json | jq -ecS '{id, name, nets: [.shape.devices[] | select(.kind == "net")
      | {name, names, network, address: (.address // error("no address"))}]} | select(.nets != [])'
    vx machine exec "$machine" -- ip -4 addr show eth0 | grep -o 'inet [0-9.]*'
  done
}
kept() { # after what
  [ "$(lives)" = "$BEFORE" ] || fail "a machine started again in the $1: its memory is lost"
  [ "$(known)" = "$WHO" ] || fail "a machine has another name or address after the $1: $(known)"
}
change() { # begins a change of both, and writes the new side in each copy
  local machine
  CHANGE=$(vx change begin "${MACHINES[@]}" --json | jq -er .id)
  for machine in "${MACHINES[@]}"; do vx change exec "$CHANGE" "$machine" -- sh -c "echo $1 >/side"; done
}
held() { # while a change is open, nobody else may stop or remove a machine of it
  local word said
  for word in stop remove; do
    if said=$(vx machine "$word" "${MACHINES[0]}" 2>&1); then fail "$word of a machine in an open change was taken"; fi
    grep -qF "part of a change of several machines" <<<"$said" || fail "$word was refused for another reason than the change: $said"
  done
  echo "stop and remove are refused while the change is open"
}
ends() { # the exit code that it must have, command...
  local want=$1 code=0; shift
  "$@" || code=$?
  [ "$code" = "$want" ] || fail "$* ended with $code, not $want"
}

disk_of() { vx disk from-image "$BUSYBOX" --architecture x86-64 --name "$NAME-$1" --json | jq -r .id; }
NET=$(vx network create --name "$NAME" --json | jq -er .id)
for number in a b; do
  ON=(); [ "${#WORKERS[@]}" = 0 ] || ON=(--on "${WORKERS[${#MACHINES[@]}]}")
  disk=$(disk_of "$number"); vx disk wait "$disk" >/dev/null
  MACHINES+=("$(vx machine create "$disk" --name "$NAME-$number" --cpus 1 --memory 256M "${ON[@]}" \
    --net "eth0=$NET" --known-as "eth0=$number" --wait --json -- sh -c "$LIFE" | jq -r .id)")
done
sleep 1
BEFORE=$(lives) WHO=$(known)
echo "$WHO"
RUNS_ON=$(for machine in "${MACHINES[@]}"; do vx machine get "$machine" --json | jq -er .on; done)
[ "${#WORKERS[@]}" = 0 ] || [ "$RUNS_ON" = "$(printf '%s\n' "${WORKERS[@]}")" ] || fail "the machines run on $RUNS_ON"
echo "they run on: ${RUNS_ON//$'\n'/, }"
change new
held
ends 0 vx change commit "$CHANGE" --json
both /side new
kept commit
change never
ends 0 vx change abort "$CHANGE" --json
both /side new
kept abort
echo "PASS: two machines changed together, and a change given up, with their memory kept"
