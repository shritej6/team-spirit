#!/usr/bin/env bash
# Checks real machines that restart themselves between two random questions. It runs
# both programs of restart.sh, each in a machine of its own, with the engine in the
# present folder. It prints the worlds and the totals. Here nothing is compared:
# the caller does that.
# usage: restart-machines.sh PATH_TO_QPU_KO DIRECTORY
# x86-64 server only, with the patched monitor.
set -euo pipefail
MODULE=$(realpath "${1:?driver}"); OUT=$(realpath "${2:?directory}")
PROGRAM=$(realpath "$(dirname "$0")/restart.sh")
. scripts/env.sh
echo '{"rare": ["1/1000"]}' >"$OUT/models.json"
for KIND in draw coin; do
  MACHINE=$(scripts/start-machine.sh "restart-$KIND-$$" "$MODULE" "$PROGRAM" "$KIND")
  scripts/explore.sh "$MACHINE" "$OUT" "$KIND" --models "$OUT/models.json" || echo "explore.sh ended with $?" >&2
  cat "$OUT/$KIND.worlds"
  jq -c --arg kind "$KIND" '{program: $kind, failed, passed, unknown, worlds}' "$OUT/$KIND.json"
done
