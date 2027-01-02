# A small program under test, for the shell of a machine that has /dev/qpu0. It
# measures five qubits with even chances, and fails when all give 1. So it makes
# 32 worlds, and its failure rate is exactly 1/32.
# shellcheck shell=busybox
RESET=1 GATE=2 MEASURE=3 VERDICT=5 H=0
exec 3<>/dev/qpu0 || exit 1

# A request is five little-endian 32-bit numbers: what, n1, n2, n3 and the length of a
# text, here 0. `word` writes one number, which must be below 256.
word() { printf '\\%03o\\000\\000\\000' "$1"; }
ask() { # what n1 n2
  # shellcheck disable=SC2059 # the format is the request
  printf "$(word "$1")$(word "$2")$(word "$3")$(word 0)$(word 0)" >&3 || exit 1
}

ask $RESET 5 0
SEEN=""
for qubit in 0 1 2 3 4; do
  ask $GATE $H $qubit
  ask $MEASURE $qubit 0
  SEEN=$SEEN$(cat <&3)
done
if [ "$SEEN" = 11111 ]; then ask $VERDICT 0 0; else ask $VERDICT 1 0; fi
