#!/usr/bin/env bash
# Notes in a build of the shield from which code it was made, so that a run of
# Mission Control can say which version it tested. Call it right after the build:
# it cannot see whether the build is an older one. Leaves made-from.json in the build:
# the commit, and Git's id for each path that release/upgrade.json names.
# usage: note-build.sh shield/build|shield/build-before COMMIT
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
BUILD=${1:?build}; COMMIT=$(git rev-parse --verify "${2:?commit}^{commit}")
[ -f "$BUILD/agent.so" ] || { echo "there is no build in $BUILD" >&2; exit 1; }
jq -r '.code[]' release/upgrade.json | while read -r path; do
  jq -n --arg path "$path" --arg id "$(git rev-parse --verify "$COMMIT:$path")" '{($path): $id}'
done | jq -s --arg commit "$COMMIT" '{commit: $commit, code: add}' >"$BUILD/made-from.json"
