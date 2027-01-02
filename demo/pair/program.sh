# Teleportation (simulated) between two machines. They share only messages and the
# engine's register of qubits. Each may only touch the qubits that it holds.
# usage: sh program.sh sender|receiver|wrong
#
# The sender makes a shared pair, gives one half away, and measures. At each
# measurement both machines are copied, while the receiver waits for the two bits.
# The receiver corrects its half and checks it. "wrong" leaves out the second bit's correction.
# shellcheck shell=busybox
RESET=1 GATE=2 MEASURE=3 VERDICT=5 SEND=6 RECEIVE=7 GIVE=8
H=0 X=1 Z=3 S=4 T=5 CX=6

exec 3<>/dev/qpu0 || exit 1

word() { printf '\\%03o\\000\\000\\000' "$1"; }
ask() { # what n1 n2 n3 [text]
  # shellcheck disable=SC2059 # the format is the request
  printf "$(word "$1")$(word "$2")$(word "$3")$(word "$4")$(word "${#5}")$5" >&3 || exit 1
}
gate() { ask $GATE "$1" "$2" "${3:-0}"; }
measure() { ask $MEASURE "$1" 0 0; cat <&3; }

if [ "$1" = sender ]; then
  ask $RESET 3 1 0
  gate $H 0; gate $T 0                          # the state to move
  gate $H 1; gate $CX 1 2; ask $GIVE 2 1 0      # the shared pair
  gate $CX 0 1; gate $H 0
  FIRST=$(measure 0)
  SECOND=$(measure 1)
  ask $SEND 1 0 0 "$FIRST$SECOND"
  exit 0
fi

ask $RESET 0 1 0                                # uses the register the sender set up
ask $RECEIVE 0 0 0; BITS=$(cat <&3)
if [ "${BITS#?}" = 1 ] && [ "$1" = receiver ]; then gate $X 2; fi
if [ "${BITS%?}" = 1 ]; then gate $Z 2; fi
gate $Z 2; gate $S 2; gate $T 2; gate $H 2      # undoes the state: Z S T is T backwards
LAST=$(measure 2)
if [ "$LAST" = 0 ]; then RESULT=1; else RESULT=0; fi
ask $VERDICT $RESULT 0 0 "received $BITS, then $LAST"
