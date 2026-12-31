#!/usr/bin/env bash
# NVIDIA cudaq-qec issue 1010 in real machines: bounds how often a second shot
# is decoded wrongly after clear_corrections(), when each of the 136 possible
# errors has a chance of 1/1000. After reset_decoder(), the control, it never is.
# Prints one JSON object. usage: test-nvidia.sh PATH_TO_QPU_KO WORLDS PARALLEL
# CHECK_PYTHON, a Python with cudaq-qec, has the checker repeat each failed
# world as an ordinary process, without Virtax.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; WORLDS=${2:?worlds}; PARALLEL=${3:?parallel}
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
python3 demo/nvidia/two_shots.py --model 1/1000 >"$WORK/models.json"
echo "installing cudaq-qec in a machine" >&2
export BOOT_DISK MEMORY=2G
INSTALLED=$(scripts/nvidia-disk.sh)

for call in clear_corrections reset_decoder; do
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "nvidia-$call" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  machine=$(scripts/start-machine.sh "nvidia-$call-$$" "$MODULE" demo/nvidia/program.sh "$call")
  scripts/explore.sh "$machine" "$WORK" "$call" --models "$WORK/models.json" \
    --worlds "$WORLDS" --parallel "$PARALLEL" --world-seconds 120
  grep '"failed"' "$WORK/$call.worlds" | head -12 >&2 || true
done
vx disk remove "$INSTALLED" >/dev/null
repeated=0
if [ -n "${CHECK_PYTHON:-}" ]; then
  export PYTHONPATH="$PWD/repro/cudaq-qec-1010"
  python3 -m checker --only-failed --repeat 1 --timeout 120 --models "$WORK/models.json" "$WORK/clear_corrections.worlds" -- \
    "$CHECK_PYTHON" demo/nvidia/two_shots.py clear_corrections >"$WORK/repeated"
  repeated=$(jq .repeated "$WORK/repeated")
fi
jq -n --slurpfile bug "$WORK/clear_corrections.json" --slurpfile control "$WORK/reset_decoder.json" \
  --argjson seconds "$(cat "$WORK/clear_corrections.seconds")" --argjson repeated "$repeated" --argjson parallel "$PARALLEL" \
  '{issue: "https://github.com/NVIDIA/cudaq-qec/issues/1010", error_chance: "1/1000", possible_errors: 136,
    clear_corrections: $bug[0], reset_decoder: $control[0], seconds: $seconds, parallel: $parallel,
    failed_worlds_repeated_without_virtax: $repeated}' | tee "$WORK/all"
jq -e '.clear_corrections.failure_rate_at_least > 0 and .reset_decoder.failure_rate_at_least == 0' "$WORK/all" >/dev/null ||
  { echo "FAIL: the bug and its control do not differ as expected" >&2; exit 1; }
