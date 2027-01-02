# Sixty bits, each stored three times and read back by majority vote, run by
# the shell of a machine that has /dev/qpu0. usage: sh program.sh
#
# One question to the quantum device (simulated), a DRAW, says which of the 180
# stored copies flipped. A bit comes back wrong
# when two of its three copies did. The exact chance of that is known, see
# models.py, so the engine's range can be checked against it.
# shellcheck shell=busybox
DRAW=4 VERDICT=5
exec 3<>/dev/qpu0 || exit 1

word() { printf '\\%03o\\000\\000\\000' "$1"; }
ask() { # what n1 [text]
  # shellcheck disable=SC2059 # the format is the request
  printf "$(word "$1")$(word "$2")$(word 0)$(word 0)$(word "${#3}")$3" >&3 || exit 1
}

ask $DRAW 0 vote
FLIPPED=$(cat <&3)
WRONG="" LAST=""
if [ "$FLIPPED" != none ]; then
  # Copies 3n, 3n+1 and 3n+2 belong to bit n, and the numbers come sorted.
  for copy in $(echo "$FLIPPED" | tr , ' '); do
    bit=$((copy / 3))
    [ "$bit" != "$LAST" ] || WRONG=$bit
    LAST=$bit
  done
fi
if [ -z "$WRONG" ]; then ask $VERDICT 1; else ask $VERDICT 0 "bit $WRONG"; fi
echo "Stored copies that flipped: $FLIPPED. Bits read wrong: ${WRONG:-none}." >&2
