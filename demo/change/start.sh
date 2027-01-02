#!/usr/bin/env bash
# Starts one wave of the counted trials on GitHub, by a push to this branch.
# usage: start.sh WAVE COMMIT BUILD [SEED]
#   WAVE    a file of demo/change/waves without .json
#   COMMIT  the candidate. It is merged, if it is not in this branch yet
#   BUILD   what `vx cluster version` must say. The workflow refuses any other build
#   SEED    another seed than that of the wave: for a second wave, or to replace lost trials
# The wave "rehearse" is never counted, and the name of its run says so.
# DRY=1 does all but the push. It refuses while a run of this branch goes on, since a push
# would cancel it, and a seed that was used before, since no trial may be counted twice.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/../.."
WAVE=$1 COMMIT=$2 BUILD=$3 SEED=${4:-} BRANCH=change/s5-kills FILE=demo/change/wave.json
REPOSITORY=shritej6/team-spirit
stop() { echo "refused: $*" >&2; exit 1; }
[ "$(git branch --show-current)" = "$BRANCH" ] || stop "this is not $BRANCH"
[ -z "$(git status --porcelain)" ] || stop "there are changes that are not committed"
[[ $BUILD =~ ^[0-9a-f]{16}$ ]] || stop "$BUILD is no build"
[ -f "demo/change/waves/$WAVE.json" ] || stop "there is no wave $WAVE"
GOING=$(gh run list -R "$REPOSITORY" -b "$BRANCH" -L 20 --json status,databaseId --jq '[.[] | select(.status != "completed") | .databaseId] | join(" ")')
[ -z "$GOING" ] || stop "run $GOING goes on, and a push would cancel it"
SEED=${SEED:-$(jq .seed "demo/change/waves/$WAVE.json")}
[[ $SEED =~ ^[0-9]+$ ]] || stop "$SEED is no seed"
USED=$(git log --format=%H -- "$FILE" | while read -r one; do git show "$one:$FILE" | jq .seed; done)
! grep -qx "$SEED" <<<"$USED" || stop "seed $SEED was used before"
if ! git merge-base --is-ancestor "$COMMIT" HEAD; then
  git merge --no-edit "$COMMIT" || { git merge --abort; stop "$COMMIT does not merge cleanly"; }
fi
NEW=$(jq --arg build "$BUILD" --argjson seed "$SEED" '.build = $build | .seed = $seed' "demo/change/waves/$WAVE.json")
printf '%s\n' "$NEW" >"$FILE"
python3 -B demo/change/wave.py "$FILE" | jq -c '.[] | [.prefix, .seed, .minutes, .kinds, .how]'
scripts/check.sh >/dev/null || { git checkout -- "$FILE"; stop "scripts/check.sh is red"; }
TITLE="Start the wave $WAVE with seed $SEED"
[ "$WAVE" != rehearse ] || TITLE="Rehearsal, not counted: lose servers, seed $SEED"
git commit -qm "$TITLE

On build $BUILD, which the workflow checks before any trial.

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" -- "$FILE"
[ -z "${DRY:-}" ] || { echo "DRY: nothing was pushed. $(git log --oneline -1)"; exit 0; }
git push origin "HEAD:$BRANCH"
echo "pushed. The run: gh run list -R $REPOSITORY -b $BRANCH -L 1"
