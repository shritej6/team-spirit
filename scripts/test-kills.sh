#!/usr/bin/env bash
# Kills the engine at random moments while it runs real machines, starts it
# again each time, and expects the exact result, no world lost or run twice,
# and nothing left behind. Then the same with two machines in each world.
# Needs a cluster on x86-64 with our monitor. SEED repeats the kills of an earlier run.
# usage: test-kills.sh PATH_TO_QPU_KO [KILLS]
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
MODULE=$1; KILLS=${2:-10}
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
RANDOM=${SEED:-$$}; echo "seed ${SEED:-$$}"
at_end() { [ "$1" = 0 ] || clear_runs "$WORK"; rm -rf "$WORK"; }
WORK=$(mktemp -d)
fail() { echo "FAIL: $*" >&2; tail -40 "$WORK/log" >&2; exit 1; }

engine() { # words before the engine, such as a time after which it is killed
  # shellcheck disable=SC2024 # the results are to be this user's files
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY "$@" python3 -m engine explore \
    --ledger "$WORK/kills.db" "${MACHINES[@]/#/--machine=}" >"$WORK/result.json" 2>>"$WORK/log"
}

check() { # the exact result as JSON, machine...
  local expected=$1 killed=0 machine i left; shift
  MACHINES=("$@")
  rm -f "${WORK:?}"/*
  for machine; do vx machine exec "$machine" -- touch /go; done
  for ((i = 0; i < KILLS; i++)); do
    if engine timeout -s KILL "0.$((RANDOM % 7 + 2))$((RANDOM % 10))"; then echo "finished before kill $((i + 1))"; break; fi
    killed=$((killed + 1))
  done
  echo "killed $killed times"
  engine env || fail "the engine did not finish"
  cat "$WORK/result.json"
  [ "$killed" -ge 3 ] || fail "too few kills to show anything"
  jq -e --argjson expected "$expected" '{failed, passed, unknown, worlds} == $expected' \
    "$WORK/result.json" >/dev/null || fail "not the exact result"
  # The engine names all that it makes qf-... Its first machines must be gone too.
  left=$(for kind in machine point disk; do vx "$kind" list --json | jq -r --arg all " $* " \
    '.[][] | select((.name // "" | startswith("qf-")) or (.id as $id | $all | contains(" \($id) "))) | .id'; done)
  [ -z "$left" ] || fail "left behind: $left"
  echo "PASS: the exact result after $killed kills, nothing left behind"
}

COINS=$(scripts/start-machine.sh "kills-$$" "$MODULE" engine/tests/coins.sh)
check '{"failed":"1/32","passed":"31/32","unknown":"0","worlds":{"failed":1,"passed":31,"split":31}}' "$COINS"
SENDER=$(scripts/start-machine.sh "kills-sender-$$" "$MODULE" demo/pair/program.sh sender)
RECEIVER=$(scripts/start-machine.sh "kills-receiver-$$" "$MODULE" demo/pair/program.sh wrong)
check '{"failed":"1/4","passed":"3/4","unknown":"0","worlds":{"failed":2,"passed":4,"split":5}}' "$SENDER" "$RECEIVER"
