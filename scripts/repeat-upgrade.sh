#!/usr/bin/env bash
# Runs every recorded future of the killed upgrade again on this computer,
# without Virtax: the older shield's 95 and the fixed shield's 53. The checker
# compares the verdicts with the records. A future that does not end the same
# each time "varies", and never agrees.
# Leaves before.json and now.json (what the checker says), and before.jsonl and
# now.jsonl (each run with its note) in DIRECTORY.
# Needs root, nginx and OpenSSL of Ubuntu 24.04 (x86-64), and what
# build-shield.sh needs. usage: repeat-upgrade.sh DIRECTORY [TIMES]
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
OUT=${1:?directory}; TIMES=${2:-3}
OLDER=40eee0fea57fef7587be5977616a89be2e02f76f   # the last commit with the fault
PACKAGES=results/evidence
TESTED=shield/build-before/tested               # scripts/pack-upgrade.sh uses it too
[ "$(id -u)" = 0 ] || { echo "run as root: looking into nginx needs it" >&2; exit 2; }
mkdir -p "$OUT"; rm -f "$OUT"/{before,now}.json*

same_code() { # before|now, a commit: has it the code that the package names?
  local path id
  while read -r path id; do
    [ "$(git rev-parse "$2:$path")" = "$id" ] || { echo "not the recorded code: $path" >&2; exit 2; }
    [ "$2" != HEAD ] || git diff --quiet HEAD -- "$path" || { echo "changed here: $path" >&2; exit 2; }
  done < <(jq -r '.code | to_entries[] | "\(.key) \(.value)"' "$PACKAGES/upgrade-$1/manifest.json")
}

older_shield() { # as .github/workflows/split.yml makes its parts for the recorded run
  local paths
  rm -rf shield/build-before; mkdir -p "$TESTED"
  git archive HEAD checker demo shield | tar -x -C "$TESTED"
  # Its other files have changed since too. So it runs in a folder with those of its time.
  mapfile -t paths < <(jq -r '.code | keys[]' "$PACKAGES/upgrade-before/manifest.json")
  (cd "$TESTED" && rm -rf "${paths[@]}")
  git archive "$OLDER" "${paths[@]}" | tar -x -C "$TESTED"
  mkdir "$TESTED/shield/build-before"
  cp shield/build/{agent,oqsprovider}.so "$TESTED/shield/build-before/"
  gcc -O2 -o "$TESTED/shield/build-before/inject" "$TESTED/shield/agent/inject.c"
}

repeat() { # before|now -> 0: all agree
  local package=$PACKAGES/upgrade-$1 code=0 at=.
  [ "$1" = now ] || at=$TESTED
  python3 -m checker --json --repeat "$TIMES" --parallel "$(nproc)" --models "$package/models.json" \
    "$package/records.jsonl" -- python3 -B "$at/checker/upgrade.py" "$1" "$package/steps.json" "$OUT/$1.jsonl" \
    >"$OUT/$1.json" || code=$?
  jq -c --arg how "$1" --arg times "$TIMES" \
    '{how: $how, times: $times, ok, agree: .repeated, differs, varies, failure_rate_between}' "$OUT/$1.json"
  return "$code"
}

git cat-file -e "$OLDER" 2>/dev/null || git fetch -q --depth 1 origin "$OLDER"
same_code before "$OLDER"; same_code now HEAD
scripts/build-shield.sh
older_shield
WORST=0
for how in before now; do repeat "$how" || { code=$?; [ "$WORST" = 1 ] || WORST=$code; }; done
[ "$WORST" = 0 ] || { echo "FAIL: not every future ended as recorded" >&2; exit "$WORST"; }
echo "PASS: every recorded future ended as recorded, $TIMES times each, without Virtax"
