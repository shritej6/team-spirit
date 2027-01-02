# Source this file, with ROOT set to our repository: which patches our change has, and how they
# go on Virtax v0.1.29. For build-change.sh and test-change-fast.sh.
# shellcheck shell=bash
PINNED=9b72aa87b587c453deee2bed14985a1e7dbb6124

list_patches() {
  local folder
  for folder in ${PATCHES:-"$ROOT/virtax/patches" "$ROOT/virtax/change"}; do
    [ ! -d "$folder" ] || find "$folder" -name '*.patch' | LC_ALL=C sort
  done
}
apply_patches() {
  local patch
  git cat-file -e "$PINNED^{commit}" || { echo "the checkout lacks Virtax v0.1.29 ($PINNED)" >&2; exit 1; }
  git checkout -q --force --detach "$PINNED"
  git clean -fdq
  for patch; do
    git apply --index "$patch" || { echo "$(basename "$patch") does not apply after the ones before it" >&2; exit 1; }
  done
}
