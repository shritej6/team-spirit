#!/usr/bin/env bash
# One run for the app: starts a machine with a demo program in it and runs its
# futures. usage: run-program.sh PATH_TO_QPU_KO DIRECTORY DEMO ARGUMENT WORLDS PARALLEL [models]
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; OUT=${2:?directory}; DEMO=${3:?demo}; ARGUMENT=${4-}; WORLDS=${5:?worlds}; PARALLEL=${6:?parallel}
OPTIONS=()
if [ "${7:-}" = models ]; then
  python3 "demo/$DEMO/models.py" model >"$OUT/models.json"
  OPTIONS+=(--models "$OUT/models.json")
fi
MACHINE=$(scripts/start-machine.sh "app-$DEMO-$$" "$MODULE" "demo/$DEMO/program.sh" "$ARGUMENT")
scripts/explore.sh "$MACHINE" "$OUT" run --worlds "$WORLDS" --parallel "$PARALLEL" "${OPTIONS[@]}"
