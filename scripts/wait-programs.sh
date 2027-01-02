#!/usr/bin/env bash
# Waits until the cluster says that all its nodes run one build, that build is the one in the
# folder, and the log follows its newest rules. Fails after two minutes, with what it says.
# usage: wait-programs.sh FOLDER
set -euo pipefail
[ $# = 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
FOLDER=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
. scripts/env.sh
SAID=
for _ in $(seq 60); do
  SAID=$(vx cluster version --json 2>&1) || true
  if jq -e --slurpfile ours "$FOLDER/build.json" '.build == $ours[0].cluster_build
      and (.differing // [] | length) == 0 and .rules == $ours[0].applies.to' <<<"$SAID" >/dev/null 2>&1; then
    echo "every node runs build $(jq -r .build <<<"$SAID"), rules $(jq -r .rules <<<"$SAID")"
    exit 0
  fi
  sleep 2
done
echo "the cluster does not run our programs on every node: $SAID" >&2
vx node list >&2 || true
exit 1
