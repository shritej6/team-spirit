#!/usr/bin/env bash
# Packs both recorded runs of the killed upgrade anew, in format 2, after every
# future ran again on this computer without Virtax. Run repeat-upgrade.sh first:
# it builds both versions of the shield. The published packages are only read.
# Needs root. Leaves DIRECTORY/upgrade-before and DIRECTORY/upgrade-now.
# usage: pack-upgrade.sh DIRECTORY
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
OUT=${1:?directory}
[ "$(id -u)" = 0 ] || { echo "run as root: looking into nginx needs it" >&2; exit 2; }

pack() { # before|now, the commit that the recorded run tested, and the folder that has its shield
  local old=results/evidence/upgrade-$1
  git cat-file -e "$2" 2>/dev/null || git fetch -q --depth 1 origin "$2"
  # The memory of the recorded run's computer was not noted, so it is left out.
  python3 -m evidence pack "$old" "$OUT/upgrade-$1" --commit "$2" --parallel "$(nproc)" \
    --kind live --virtax 0.1.29 --cpus 4 --nested yes --at-once 4 \
    --limit "One nginx server with two worker processes was tried" \
    --limit "The upgrade was killed just before each of its steps, and not at moments in between" \
    --limit "Run again, only the results were compared, not how many connections were cut off" \
    --limit "The same test program judged both times, so a fault in how it judges would not be seen" \
    -- python3 -B "$3/checker/upgrade.py" "$1" "$old/steps.json" |
    jq -c --arg how "$1" '{how: $how, ok, id, level, repeated: .checks.repeated}'
}

pack before 40eee0fea57fef7587be5977616a89be2e02f76f shield/build-before/tested
pack now "$(jq -r .origin.commit results/evidence/upgrade-now/manifest.json)" .
