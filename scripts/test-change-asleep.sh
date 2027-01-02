#!/usr/bin/env bash
# A machine that a copy calls is never left behind, also when it cannot answer: it sleeps, or
# another change holds it. Then the change must be cancelled, because that machine would go on
# old beside the new one.
# First the control: the same call to a machine that runs lets it join, and both change.
# usage: test-change-asleep.sh
# Needs a cluster that runs our programs. Prints one line of JSON for each case, and ends with 0
# when every case came out as it must.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
NAME=change-asleep-$$ A='' B='' NET='' OPEN=() RED=0
at_end() {
  local code=$? one
  for one in "${OPEN[@]}"; do vx change abort "$one" >/dev/null 2>&1 || true; done
  for one in $A $B; do
    vx machine stop "$one" --wait >/dev/null 2>&1 || true
    vx machine remove "$one" --disks all >/dev/null || echo "left over: $one" >&2
  done
  [ -z "$NET" ] || vx network remove "$NET" >/dev/null || echo "left over: $NET" >&2
  exit "$code"
}
trap at_end EXIT

# A number that is only in memory, and a door that says which side the machine is on.
# shellcheck disable=SC2016 # for the shell in the machine
LIFE='mkdir -p /www; echo old >/www/side; httpd -p 8000 -h /www; L=$(cat /proc/sys/kernel/random/uuid); while :; do echo "$L" >/now; mv /now /life; sleep 0.2; done'
inside() { vx machine exec "$1" -- cat "$2"; }
lives() { echo "$(inside "$A" /life) $(inside "$B" /life)"; }
make() { # letter
  local disk
  disk=$(vx disk from-image "$BUSYBOX" --architecture x86-64 --name "$NAME-$1" --json | jq -er .id)
  vx disk wait "$disk" >/dev/null
  vx machine create "$disk" --name "$NAME-$1" --cpus 1 --memory 256M --net "eth0=$NET" \
    --wait --json -- sh -c "$LIFE" | jq -er .id
}
change() { # new side, seconds to wait for the answer: changes the copy of a, which then calls b
  CHANGE=$(vx change begin "$A" --ripple --limit 20 --json | jq -er .id)
  OPEN+=("$CHANGE")
  # No answer is what two of the cases expect, so how the call ends is only shown.
  CALL=0
  vx change exec "$CHANGE" "$A" -- sh -c \
    "echo $1 >/www/side; wget -q -T $2 -O /dev/null http://$ADDRESS:8000/side" || CALL=$?
  COMMIT=0
  vx change commit "$CHANGE" --json >/dev/null || COMMIT=$?
}
judge() { # case, commit, state, number of members, side of a
  local seen side kept=true
  seen=$(vx change status "$CHANGE" --json || true)
  side=$(inside "$A" /www/side)
  [ "$(lives)" = "$BEFORE" ] || kept=false
  jq -cn --arg case "$1" --argjson call "$CALL" --argjson commit "$COMMIT" --argjson seen "$seen" \
    --arg side "$side" --argjson kept "$kept" --argjson want "[$2, \"$3\", $4, \"$5\", true]" \
    '{case: $case, call: $call, commit: $commit, state: $seen.state, why: $seen.why,
      members: ($seen.members | length), a: $side, memory_kept: $kept}
     | . + {good: ([.commit, .state, .members, .a, .memory_kept] == $want)}' | tee /dev/stderr |
    jq -e .good >/dev/null || RED=$((RED + 1))
}

NET=$(vx network create --name "$NAME" --json | jq -er .id)
A=$(make a) B=$(make b)
ADDRESS=$(vx machine get "$B" --json | jq -er '.shape.devices[] | select(.kind == "net") | .address')
sleep 1
BEFORE=$(lives)

change first 15
judge "control: b runs" 0 done 2 first
[ "$RED" = 0 ] || { echo "FAIL: the control is red, so the other cases would say nothing" >&2; exit 1; }

vx machine hibernate "$B" --wait >/dev/null
change second 4
vx machine wake "$B" --wait >/dev/null
judge "b sleeps" 1 aborted 1 first

OTHER=$(vx change begin "$B" --limit 120 --json | jq -er .id)
OPEN+=("$OTHER")
change third 4
vx change abort "$OTHER" >/dev/null
judge "another change holds b" 1 aborted 1 first

[ "$RED" = 0 ] || { echo "FAIL: $RED of 2 cases left a called machine behind, or lost something" >&2; exit 1; }
echo "PASS: no called machine was left behind"
