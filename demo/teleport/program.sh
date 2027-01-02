# Quantum teleportation (simulated), run by the shell of a machine that has
# /dev/qpu0. Its right answer is known, so it tests the engine.
# usage: sh program.sh [right|wrong]
#
# Qubit 0 is given a state, which is moved to qubit 2 by a shared pair (1, 2)
# and two measured bits. Undoing the state on qubit 2 must then give 0 always.
# "wrong" leaves out the correction for the second bit: the last measurement is
# 1 in half of the worlds where that bit is 1, a quarter of all.
#
# All that it knows is in its memory. So a copy that goes on has that memory.
# shellcheck shell=busybox
RESET=1 GATE=2 MEASURE=3 VERDICT=5
H=0 X=1 Z=3 S=4 T=5 CX=6

exec 3<>/dev/qpu0 || exit 1

word() { # number below 256 -> its four bytes, as printf wants them
  printf '\\%03o\\000\\000\\000' "$1"
}
ask() { # what n1 n2 n3 [text]
  # shellcheck disable=SC2059 # the format is the request
  printf "$(word "$1")$(word "$2")$(word "$3")$(word "$4")$(word "${#5}")$5" >&3 || exit 1
}
gate() { ask $GATE "$1" "$2" "${3:-0}"; }
measure() { ask $MEASURE "$1" 0 0; cat <&3; }

CORRECTIONS=${1:-right}
ask $RESET 3 0 0
gate $H 0; gate $T 0                          # the state to move
gate $H 1; gate $CX 1 2                       # the shared pair
gate $CX 0 1; gate $H 0
FIRST=$(measure 0)
SECOND=$(measure 1)
if [ "$SECOND" = 1 ] && [ "$CORRECTIONS" = right ]; then gate $X 2; fi
if [ "$FIRST" = 1 ]; then gate $Z 2; fi
gate $Z 2; gate $S 2; gate $T 2; gate $H 2    # undoes the state: Z S T is T backwards
LAST=$(measure 2)
if [ "$LAST" = 0 ]; then RESULT=1; else RESULT=0; fi
ask $VERDICT $RESULT 0 0 "bits $FIRST$SECOND, then $LAST"
echo "Measured bits: $FIRST and $SECOND. The last check gave $LAST and must give 0." >&2
