#!/usr/bin/env bash
# Fails unless this many worlds of a run ended with a verdict. A range from 0 to 1 holds
# every right answer, so a check of the range alone passes when nothing ended.
# usage: all-ended.sh RESULT.json WORLDS
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
jq -e --argjson asked "$2" '(.worlds.passed // 0) + (.worlds.failed // 0) == $asked' "$1" >/dev/null ||
  { echo "FAIL: not each of $2 worlds has a verdict: $(jq -c .worlds "$1")" >&2; exit 1; }
