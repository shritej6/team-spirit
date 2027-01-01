#!/usr/bin/env bash
# Removes the failed machines that earlier runs kept to look inside, with their
# disks. Only those: the engine names them kept-... usage: drop-kept.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
for MACHINE in $(vx machine list --json | jq -r '.machines[] | select(.name // "" | startswith("kept-")) | .id'); do
  vx machine stop "$MACHINE" --force --wait >/dev/null
  vx machine remove "$MACHINE" --disks all >/dev/null
done
