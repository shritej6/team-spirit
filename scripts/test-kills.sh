#!/usr/bin/env bash
# Kills the engine at random moments while it runs real machines, starts it
# again each time, and expects the exact result, no world lost or run twice,
# and nothing left behind. usage: test-kills.sh PATH_TO_QPU_KO [KILLS]
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?usage: test-kills.sh PATH_TO_QPU_KO [KILLS]}; KILLS=${2:-10}
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
RANDOM=${SEED:-$$}; echo "seed ${SEED:-$$}"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
MACHINE=$(scripts/start-machine.sh "kills-$$" "$MODULE" demo/teleport/program.sh wrong)
vx machine exec "$MACHINE" -- touch /go

engine() { # words before the engine, such as a time after which it is killed
  # shellcheck disable=SC2024 # the results are to be this user's files
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY "$@" python3 -m engine explore \
    --ledger "$WORK/kills.db" --machine "$MACHINE" >"$WORK/result.json" 2>>"$WORK/log"
}
killed=0
for ((i = 0; i < KILLS; i++)); do
  if engine timeout -s KILL "0.$((RANDOM % 7 + 2))$((RANDOM % 10))"; then echo "finished before kill $((i + 1))"; break; fi
  killed=$((killed + 1))
done
echo "killed $killed times"
engine env || { tail -40 "$WORK/log" >&2; exit 1; }
cat "$WORK/result.json"
fail() { echo "FAIL: $*" >&2; tail -40 "$WORK/log" >&2; exit 1; }
[ "$killed" -ge 3 ] || fail "too few kills to show anything"
jq -e '.failed == "1/4" and .passed == "3/4" and .unknown == "0" and .worlds == {failed: 2, passed: 4, split: 5}' \
  "$WORK/result.json" >/dev/null || fail "not the exact result"
LEFT=$(for kind in machine point disk; do vx "$kind" list --json | jq -r --arg m "$MACHINE" \
  '.[][] | select((.name // "" | startswith("qf-")) or .id == $m) | .id'; done)
[ -z "$LEFT" ] || fail "left behind: $LEFT"
echo "PASS: the exact result after $killed kills, nothing left behind"
