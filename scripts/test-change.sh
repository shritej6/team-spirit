#!/usr/bin/env bash
# Trials of `vx change` on real machines: something is killed at a moment of a fixed seed,
# and the record is written. Then the judge (checker/whole.py) reads the record.
# stock: the control. A script upgrades two machines on Virtax as it is, and is killed.
# usage: test-change.sh stock|one|two DIRECTORY [words of demo/change/trial.py]
# one needs the cluster of demo/hold/cluster.sh, two that of demo/change/servers.sh.
# BOOK and CLIENT name other programs for the machines and for the client outside. Without
# them it is the order book with its customers, demo/change/book.py and client.py.
# BUILD, when it is set, is the one build of the cluster whose trials are counted.
# Exit code for one and two: that of the judge. 0 only when every trial passed: unknown is no
# pass, a change that has not ended in time is red, a machine that lost its memory is red, and a trial whose server was helped is not counted. For stock: 0 when each trial was watched and at least one killed script left a mix.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
WHAT=$1 OUT=$2; shift 2
[ "$(uname -m)" = x86_64 ] || { echo "refused: starting a machine from a point crashes the Linux VM on a Mac" >&2; exit 2; }
WORDS=(--image "$PYTHON_SLIM" --book "${BOOK:-demo/change/book.py}"
  --client "${CLIENT:-demo/change/client.py}" "$@")
case $WHAT in
stock)
  python3 -B demo/change/stock.py "$OUT" --place one "${WORDS[@]}"
  python3 -B demo/change/record.py check "$OUT"
  python3 -B demo/change/stock.py count "$OUT" | tee "$OUT/mixes.json"
  case " $* " in *" --moment none "*) exit 0 ;; esac   # the price of the script: nothing was killed
  jq -e '[to_entries[] | select(.key != "not killed") | .value.mix // 0] | add > 0' "$OUT/mixes.json" >/dev/null ||
    { echo "FAIL: no killed script left a mix, so this control shows nothing" >&2; exit 1; }
  ;;
one | two)
  WATCHED=0
  python3 -B demo/change/trial.py "$OUT" --place "$WHAT" "${WORDS[@]}" || WATCHED=$?
  FORM=0; python3 -B demo/change/record.py check "$OUT" || FORM=$?
  python3 -B checker/whole.py "$OUT" >"$OUT/judge.json" || JUDGED=$?
  jq 'del(.each)' "$OUT/judge.json"
  jq -c '.each[] | select(.verdict != "passed")' "$OUT/judge.json"
  # A change that hangs is a failure, also when each answer that came was right.
  ENDED=0; python3 -B demo/change/record.py ended "$OUT" || ENDED=$?
  # The judge asks for the memory of a and b. This asks all four machines, and Virtax itself.
  KEPT=0; python3 -B demo/change/memory.py "$OUT" || KEPT=$?
  # A passed trial on a server where somebody hid a known fault is no proof.
  COUNTS=0; python3 -B demo/change/record.py counts "$OUT" ${BUILD:+"$BUILD"} || COUNTS=$?
  [ "$WATCHED$FORM" = 00 ] || echo "FAIL: a trial was not watched to its end ($WATCHED), or the record is not well formed ($FORM)" >&2
  [ "${JUDGED:-0}" = 0 ] || exit "$JUDGED"
  [ "$WATCHED$FORM$COUNTS$ENDED$KEPT" = 00000 ]
  ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
