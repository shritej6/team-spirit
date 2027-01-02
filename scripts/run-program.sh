#!/usr/bin/env bash
# One run for the app: starts a machine with a demo program in it, runs its
# futures, and keeps the machines of the first three that fail. DIRECTORY gets run.db,
# run.json and the other files of explore.sh. Needs a cluster on x86-64 with our monitor.
# usage: run-program.sh PATH_TO_QPU_KO DIRECTORY DEMO ARGUMENT WORLDS PARALLEL
set -euo pipefail
[ $# -ge 6 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
MODULE=${1:?driver}; OUT=${2:?directory}; DEMO=${3:?demo}; ARGUMENT=${4-}; WORLDS=${5:?worlds}; PARALLEL=${6:?parallel}
SECONDS_SILENT=30
at_end() { [ "$1" = 0 ] || clear_runs "$OUT"; } # the records stay, and so do kept machines
OPTIONS=(--worlds "$WORLDS" --parallel "$PARALLEL" --keep-failed 3)
scripts/drop-kept.sh
# A demo that needs more than BusyBox has a script for its disk.
if [ -x "scripts/$DEMO-disk.sh" ]; then
  INSTALLED=$("scripts/$DEMO-disk.sh")
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "app-$DEMO-$$" "${MINE[@]}" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  export BOOT_DISK MEMORY=256M
  # nginx, the shield and the customers need more memory and time than the small demos.
  [ "$DEMO" != upgrade ] || { MEMORY=512M; SECONDS_SILENT=90; }
fi
MACHINE=$(scripts/start-machine.sh "app-$DEMO-$$" "$MODULE" "demo/$DEMO/program.sh" "$ARGUMENT")
case "$DEMO" in
  vote | pay) python3 "demo/$DEMO/models.py" model >"$OUT/models.json" ;;
  upgrade)
    vx machine exec "$MACHINE" -- cat "/opt/upgrade/steps-$ARGUMENT" >"$OUT/steps.json"
    python3 demo/upgrade/model.py "$OUT/steps.json" >"$OUT/models.json" ;;
esac
[ ! -e "$OUT/models.json" ] || OPTIONS+=(--models "$OUT/models.json")
scripts/explore.sh "$MACHINE" "$OUT" run "${OPTIONS[@]}" --world-seconds "$SECONDS_SILENT"
