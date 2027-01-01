# A program with a start as long as you like: it works for ROUNDS rounds, asks
# which of the cases it gets, and does a little with both.
# usage: sh program.sh ROUNDS         in a machine with /dev/qpu0
#        sh program.sh ROUNDS CASE    as a plain process, for one given case
# shellcheck shell=busybox
ROUNDS=${1%% *} GIVEN=${2:-}
READY=$(busybox awk -v n="$ROUNDS" 'BEGIN { for (i = 0; i < n; i++) x = (x * 31 + i) % 1000003; print x + 0 }')

word() { printf '\\%03o\\000\\000\\000' "$1"; }
ask() { # what n1 [text]
  # shellcheck disable=SC2059 # the format is the request
  printf "$(word "$1")$(word "$2")$(word 0)$(word 0)$(word "${#3}")$3" >&3 || exit 1
}

CASE=$GIVEN
if [ -z "$GIVEN" ]; then
  exec 3<>/dev/qpu0 || exit 1
  ask 4 0 case; CASE=$(cat <&3)
fi
# One case in ten fails, and which ones depends on what the start made.
if [ $(((READY + CASE) % 10)) = 0 ]; then GOOD=0; else GOOD=1; fi
if [ -n "$GIVEN" ]; then echo "$CASE $GOOD"; else ask 5 "$GOOD" "case $CASE"; fi
