#!/usr/bin/env bash
# One machine that cannot start must hold up its own change alone, and not for ever.
# Two changes on one server, two machines each. After the first is decided, one machine of it
# cannot start. The second change must be done all the same. Then the cause goes away, and the
# first must be done too, by itself, after more failed starts than Virtax usually allows (4).
# At the end the owner has a way out as well: a forced stop of such a machine, and its removal, end its change.
# Needs programs built with virtax/planted: there a file in /run keeps one machine from
# starting. Without that fault in the programs the test fails. usage: test-stuck-member.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
NAME=stuck-$$ STOPS=/run/virtax-never-starts MACHINES=() CHANGES=()
at_end() {
  local code=$? one
  sudo rm -rf "$STOPS"
  for one in "${CHANGES[@]}"; do vx change abort "$one" >/dev/null 2>&1 || true; done
  for one in "${MACHINES[@]}"; do
    vx machine stop "$one" --wait >/dev/null 2>&1 || true
    vx machine remove "$one" --disks all >/dev/null || echo "left over: $one" >&2
  done
  exit "$code"
}
trap at_end EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }

# shellcheck disable=SC2016 # for the shell in the machine
LIFE='echo old >/side; cat /proc/sys/kernel/random/uuid >/life.new; while :; do cp /life.new /tmp.life; mv /tmp.life /life; sleep 0.2; done'
inside() { timeout 20 vx machine exec "$1" -- cat "$2"; }
create() { # name
  local disk
  disk=$(vx disk from-image "$BUSYBOX" --architecture x86-64 --name "$NAME-$1" --json | jq -er .id)
  vx disk wait "$disk" >/dev/null
  MACHINES+=("$(vx machine create "$disk" --name "$NAME-$1" --cpus 1 --memory 256M --wait --json -- sh -c "$LIFE" | jq -er .id)")
}
begin() { # two machines: a change of both, with the new side written in each copy
  local id machine
  id=$(vx change begin "$@" --json | jq -er .id)
  CHANGES+=("$id")
  for machine; do vx change exec "$id" "$machine" -- sh -c "echo new >/side"; done
}
commit() { # change, the exit code that it must have
  local code=0
  vx change commit "$1" --json || code=$?
  [ "$code" = "$2" ] || fail "the commit of $1 ended with $code, not $2"
}
is_new() { # machine, the life that it had
  [ "$(inside "$1" /side)" = new ] || fail "$1 is not on the new side"
  [ "$(inside "$1" /life)" = "$2" ] || fail "$1 lost its memory"
}
starts_failed() { sudo journalctl -u virtax-worker --since "$SINCE" --no-pager | grep -F "$1" | grep -c "planted: it never starts here" || true; }
until_true() { # seconds, command...
  local end=$((SECONDS + $1)); shift
  until "$@"; do [ "$SECONDS" -lt "$end" ] || return 1; sleep 1; done
}
failed_often() { [ "$(starts_failed "$A")" -gt 4 ]; }
# The way out for the owner when the cause does not go away. A gentle stop is refused.
forced() {
  sudo touch "$STOPS/$A"
  begin "$A" "$B"; commit "${CHANGES[2]}" 2
  if vx machine stop "$A" >/dev/null 2>&1; then fail "a gentle stop of a machine in an open change was taken"; fi
  vx machine stop "$A" --force --wait
  vx machine remove "$A" --disks all
  MACHINES=("${MACHINES[@]:1}")
  until_true 60 last_done || fail "the change did not end after the forced stop"
  if vx machine get "$A" >/dev/null 2>&1; then fail "$A is still there after it was removed"; fi
  is_new "$B" "${LIVES[1]}"
}
last_done() { vx change commit "${CHANGES[2]}" --json >/dev/null 2>&1; }
first_done() { vx change commit "${CHANGES[0]}" --json >/dev/null 2>&1; }

for one in a b c d; do create "$one"; done
A=${MACHINES[0]} B=${MACHINES[1]} C=${MACHINES[2]} D=${MACHINES[3]}
sleep 1
LIVES=(); for one in "${MACHINES[@]}"; do LIVES+=("$(inside "$one" /life)"); done
SINCE=$(date '+%Y-%m-%d %H:%M:%S')
begin "$A" "$B"
sudo mkdir -p "$STOPS"; sudo touch "$STOPS/$A"
echo "change 1: $A cannot start"
commit "${CHANGES[0]}" 2
[ "$(starts_failed "$A")" -gt 0 ] || fail "the planted fault did not stop a start: are these the planted programs?"
echo "change 2, on the same server"
begin "$C" "$D"
commit "${CHANGES[1]}" 0
is_new "$C" "${LIVES[2]}"; is_new "$D" "${LIVES[3]}"
until_true 240 failed_often || fail "the worker gave up on $A after $(starts_failed "$A") failed starts"
echo "$A failed $(starts_failed "$A") times. Now the cause goes away"
sudo rm "$STOPS/$A"
until_true 90 first_done || fail "change 1 did not end after the cause went away"
is_new "$A" "${LIVES[0]}"; is_new "$B" "${LIVES[1]}"
echo "once more, and now the owner forces a stop and removes the machine"
forced
echo "PASS: a machine that could not start held up its own change alone, and that one ended too"
