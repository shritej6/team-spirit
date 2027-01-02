#!/usr/bin/env bash
# Every different shot of one of Google's recordings, each in its own copy of a
# machine in which NVIDIA's decoding server runs. A shot is one measurement of the chip.
# The failure rate must be exactly the one that follows from Google's published answers.
# The checker counts the recorded shots again and repeats each world without Virtax.
# Prints one JSON object. usage: test-chip.sh PATH_TO_QPU_KO RECORDING PARALLEL
# Needs build-decoder.sh and fetch-chip-data.sh first. KEEP, a folder, gets the
# run in the form that the app shows.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; RECORDING=${2:?recording}; PARALLEL=${3:?parallel}
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
EXPECTED=$(python3 -m chip.prepare "chip/data/$RECORDING" "$WORK/recording")
export BOOT_DISK MEMORY=512M
BOOT_DISK=$(scripts/chip-disk.sh "$WORK/recording")
date +%s >"$WORK/chip.began"
MACHINE=$(scripts/start-machine.sh "chip-$$" "$MODULE" demo/chip/program.sh)
scripts/explore.sh "$MACHINE" "$WORK" chip --models "$WORK/recording/models.json" \
  --worlds 1000 --parallel "$PARALLEL" --world-seconds 60
python3 -m checker --repeat 1 --models "$WORK/recording/models.json" \
  --records "shots=$WORK/recording/records.txt" "$WORK/chip.worlds" -- \
  python3 -m chip.world "$WORK/recording" >"$WORK/checked.json"
jq -n --arg recording "$RECORDING" --arg expected "$EXPECTED" --argjson parallel "$PARALLEL" \
  --slurpfile found "$WORK/chip.json" --slurpfile checked "$WORK/checked.json" \
  --arg seconds "$(cat "$WORK/chip.seconds")" '{recording: $recording, parallel: $parallel,
    wrong_by_published_answers: $expected, wrong_in_virtax: $found[0].failed,
    unknown: $found[0].unknown, worlds: $found[0].worlds, seconds: ($seconds | tonumber),
    worlds_repeated_without_virtax: $checked[0].repeated}'
jq -e --arg f "$EXPECTED" '.failed == $f and .unknown == "0"' "$WORK/chip.json" >/dev/null ||
  { echo "FAIL: not the published failure rate, $EXPECTED" >&2; exit 1; }
[ -z "${KEEP:-}" ] || python3 -m app.keep "$WORK/chip" chip "$KEEP" "$PARALLEL" >&2
