#!/usr/bin/env bash
# The simulated quantum device and a hibernation. A machine has prepared qubits,
# and no result is read yet. It is hibernated and woken, and only then measures:
# teleportation must still be right in each of its four worlds.
#   between   it sleeps after its last gate, before the first question
#   open      it sleeps while its first question waits for an answer
#   lost      a planted fault: the qubits are set back to 0 after it wakes
# usage: device.sh PATH_TO_QPU_KO DIRECTORY [SECONDS]
set -euo pipefail
cd "$(dirname "$0")/../.."
. scripts/env.sh
MODULE=${1:?driver}; OUT=${2:?directory}; AWAY=${3:-10}
mkdir -p "$OUT"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT

program() { # between|open|lost -> the teleportation program, with its stop
  # shellcheck disable=SC2016 # these words belong to the program
  local stop='until [ -e /on ]; do sleep 0.1; done' first='FIRST=$(measure 0)'
  case "$1" in
    between) stop="touch /held; $stop" ;;
    open) stop='touch /held' ;;
    lost) stop="touch /held; $stop; ask \$RESET 3 0 0" ;;
  esac
  grep -qxF "$first" demo/teleport/program.sh || { echo "the program has changed" >&2; exit 1; }
  awk -v first="$first" -v stop="$stop" '$0 == first { print stop } { print }' demo/teleport/program.sh
}

try() { # between|open|lost, failed, passed
  local machine phase
  program "$1" >"$WORK/$1.sh"
  machine=$(scripts/start-machine.sh "power-device-$1-$$" "$MODULE" "$WORK/$1.sh" right)
  vx machine exec "$machine" -- touch /go
  vx machine exec "$machine" -- sh -c 'until [ -e /held ]; do sleep 0.1; done; sleep 1'
  vx machine hibernate "$machine" --wait
  phase=$(vx machine get "$machine" --json | jq -r .phase)
  [ "$phase" = hibernated ] || { echo "FAIL: the machine is $phase, not hibernated" >&2; exit 1; }
  sleep "$AWAY"
  vx machine wake "$machine" --wait
  vx machine exec "$machine" -- touch /on
  scripts/explore.sh "$machine" "$OUT" "device-$1"
  jq -e --arg f "$2" --arg p "$3" '.failed == $f and .passed == $p and .unknown == "0"' "$OUT/device-$1.json" >/dev/null ||
    { echo "FAIL: $1 should be failed $2, passed $3" >&2; cat "$OUT/device-$1.json" "$OUT/device-$1.worlds" >&2; exit 1; }
  echo "$1: failed $2, passed $3, unknown 0, after ${AWAY} s of hibernation"
}

try between 0 1
try open 0 1
try lost 1/2 1/2
echo "PASS: the simulated device keeps its qubits and its open question through a hibernation"
