#!/usr/bin/env bash
# Takes each patch of our change from the branch of its owner, and tries them on Virtax
# v0.1.29 in the order of their numbers. Writes a patch to virtax/change only if it applies
# after all before it, and says which one does not, and where. Builds nothing.
# usage: join-patches.sh VIRTAX_REPOSITORY
# The list of patches and branches is virtax/change/owners.txt: lines NUMBER-NAME.patch BRANCH.
# Exit code 1 when one was left out. Changes no branch and no checkout of Virtax.
set -euo pipefail
[ $# = 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
VIRTAX=$(cd "$1" && pwd)
. "$ROOT/scripts/change-patches.sh"
INTO=$ROOT/virtax/change
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
LEFT=0

# An index of our own in place of a checkout: the patches are tried on it alone.
try() { GIT_INDEX_FILE=$WORK/index git -C "$VIRTAX" apply --cached "$1"; }
newest() { # branch: its commit on GitHub, or here when it was not pushed
  git -C "$ROOT" rev-parse -q --verify "refs/remotes/origin/$1" || git -C "$ROOT" rev-parse -q --verify "refs/heads/$1"
}
take() { # patch, branch
  local commit name=${1%.patch}
  commit=$(newest "$2") || { echo "waits    $1: there is no branch $2"; return 1; }
  git -C "$ROOT" show "$commit:virtax/change/$1" >"$WORK/patch" 2>/dev/null ||
    { echo "waits    $1: not on $2 yet"; return 1; }
  if ! try "$WORK/patch" 2>"$WORK/why"; then
    echo "refused  $1 of $2 ${commit:0:7} does not apply after the ones before it:"
    sed 's/^/           /' "$WORK/why" | head -12
    return 1
  fi
  cp "$WORK/patch" "$INTO/$1"
  git -C "$ROOT" show "$commit:virtax/change/$name.tests" >"$INTO/$name.tests" 2>/dev/null || rm -f "$INTO/$name.tests"
  echo "taken    $1 of $2 ${commit:0:7}"
}

GIT_INDEX_FILE=$WORK/index git -C "$VIRTAX" read-tree "$PINNED"
for patch in "$ROOT"/virtax/patches/*.patch; do try "$patch"; done
rm -f "$INTO"/*.patch "$INTO"/*.tests
while read -r patch branch; do
  [ -z "$patch" ] || take "$patch" "$branch" || LEFT=1
done < <(grep -v '^#' "$INTO/owners.txt")
exit "$LEFT"
