#!/usr/bin/env bash
# Fails unless exactly WORLDS worlds of a run ended with a verdict. A world is one copy of
# the machine with its own random answers. RESULT.json is the totals file of explore.sh.
# When nothing ends, the range is 0 to 1. That range holds every right answer, so a check
# of the range alone would pass. Needs jq only.
# usage: all-ended.sh RESULT.json WORLDS
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
jq -e --argjson asked "$2" '(.worlds.passed // 0) + (.worlds.failed // 0) == $asked' "$1" >/dev/null ||
  { echo "FAIL: not each of $2 worlds has a verdict: $(jq -c .worlds "$1")" >&2; exit 1; }
