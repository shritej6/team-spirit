# A program under test that restarts its own machine between two random questions.
# It tosses a coin, writes the result to the disk and restarts. After the restart it
# runs from the top again, finds the file /tossed, and asks its second question:
# "draw"  for a rare error. It fails when there is one: exactly 1/1000 of the chance
# "coin"  for a second toss. It fails when both are alike: exactly 1/2 of the chance
# restart-machines.sh runs it on real machines.
# shellcheck shell=busybox
RESET=1 GATE=2 MEASURE=3 DRAW=4 VERDICT=5 H=0
[ -c /dev/qpu0 ] || insmod /qpu.ko || exit 1 # the restarted machine has no driver yet
exec 3<>/dev/qpu0 || exit 1

# A request is five little-endian 32-bit numbers, what, n1, n2, n3 and the length of
# the text, and then the text. `word` writes one number, which must be below 256.
word() { printf '\\%03o\\000\\000\\000' "$1"; }
ask() { # what n1 n2 text
  # shellcheck disable=SC2059 # the format is the request
  printf "$(word "$1")$(word "${2:-0}")$(word "${3:-0}")$(word 0)$(word "${#4}")$4" >&3 || exit 1
}
toss() {
  ask $RESET 1 0
  ask $GATE $H 0
  ask $MEASURE 0 0
  cat <&3
}
right() { # which program
  if [ "$1" = draw ]; then
    ask $DRAW 0 0 rare
    [ "$(cat <&3)" = none ]
  else
    [ "$(toss)" != "$(cat /tossed)" ]
  fi
}

if [ ! -s /tossed ]; then
  # The toss must be on the disk before the restart. `sleep` waits for the restart.
  toss >/tossed
  sync
  reboot -f
  sleep 3600
fi
if right "$1"; then ask $VERDICT 1 0; else ask $VERDICT 0 0; fi
