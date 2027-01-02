#!/usr/bin/env bash
# NVIDIA cudaq-qec issue 1010 in real machines: bounds how often a second shot
# is decoded wrongly after clear_corrections(), when each of the 136 possible
# errors has the given CHANCE. After reset_decoder(), the control, it never is.
# Prints one JSON object for each CHANCE.
# usage: test-nvidia.sh PATH_TO_QPU_KO WORLDS PARALLEL CHANCE...
# CHECK_PYTHON, a Python with cudaq-qec, has the checker repeat each failed
# world as an ordinary process, without Virtax.
# KEEP, a folder, gets each run with the bug in the form that the app shows.
# Needs a cluster on x86-64 with our monitor, and 2 GB of memory for each world.
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; WORLDS=${2:?worlds}; PARALLEL=${3:?parallel}; shift 3
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
export BOOT_DISK MEMORY=2G PYTHONPATH="$PWD/repro/cudaq-qec-1010"
echo "installing cudaq-qec in a machine" >&2
INSTALLED=$(scripts/nvidia-disk.sh)

explore() { # call made between the shots -> its results in $WORK
  local machine
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "nvidia-$1" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  date +%s >"$WORK/$1.began"
  machine=$(scripts/start-machine.sh "nvidia-$1-$$" "$MODULE" demo/nvidia/program.sh "$1")
  scripts/explore.sh "$machine" "$WORK" "$1" --models "$WORK/models.json" \
    --worlds "$WORLDS" --parallel "$PARALLEL" --world-seconds 120
}

repeat_failed() { # prints how many failed worlds the checker repeated and agrees with
  if [ -z "${CHECK_PYTHON:-}" ]; then echo 0; return; fi
  python3 -m checker --only-failed --repeat 1 --timeout 120 --models "$WORK/models.json" \
    "$WORK/clear_corrections.worlds" -- "$CHECK_PYTHON" demo/nvidia/two_shots.py clear_corrections | jq .repeated
}

for chance in "$@"; do
  rm -f "${WORK:?}"/*
  python3 demo/nvidia/two_shots.py --model "$chance" >"$WORK/models.json"
  explore clear_corrections
  explore reset_decoder
  repeated=$(repeat_failed)
  python3 demo/nvidia/summary.py "$chance" "$WORK" "$PARALLEL" "$repeated"
  [ -z "${KEEP:-}" ] || python3 -m app.keep "$WORK/clear_corrections" nvidia "$KEEP" "$PARALLEL" \
    "136 possible errors, each with a chance of $chance." >&2
done
vx disk remove "$INSTALLED" >/dev/null
