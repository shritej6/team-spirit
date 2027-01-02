#!/usr/bin/env bash
# run-program.sh calls it first, so that kept machines do not fill the cluster.
# Removes the failed machines that earlier runs kept to look inside, with their
# disks. Only those: the engine names them kept-... usage: drop-kept.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
KEPT=$(vx machine list --json | jq -r '.machines[] | select(.name // "" | startswith("kept-")) | .id')
for MACHINE in $KEPT; do
  vx machine stop "$MACHINE" --force --wait >/dev/null
  vx machine remove "$MACHINE" --disks all >/dev/null
done
