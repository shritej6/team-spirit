#!/usr/bin/env bash
# Builds the five programs of Virtax v0.1.29 that our change touches, with our patches, from
# one checkout: control, worker, ingress, monitor and vx. All come from one build, because
# Virtax refuses to trust a cluster whose programs were built from different sources.
# usage: build-change.sh VIRTAX_CHECKOUT OUTPUT_FOLDER
# Needs the tools of install-change-tools.sh on PATH. The checkout is reset: keep no work of
# your own in it. Writes build.json beside the programs: what was built, and from what.
# PATCHES names other folders of patches, separated by spaces. They go on in this order.
# Not the release build of Virtax: no optimisation across crates, so that it ends in minutes.
# Do not compare its speed with Virtax's own programs.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECKOUT=$(cd "$1" && pwd)
mkdir -p "$2"; OUT=$(cd "$2" && pwd)
PINNED=9b72aa87b587c453deee2bed14985a1e7dbb6124
PROGRAMS=(virtax-control virtax-worker virtax-ingress virtax-vmm vx)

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
build() { # file for cargo's messages
  CARGO_INCREMENTAL=0 CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
    VIRTAX_RELEASE=0.1.29 VIRTAX_COMMIT=$PINNED \
    cargo build --release --locked --message-format=json-render-diagnostics \
    -p virtax-control -p virtax-worker -p virtax-ingress -p virtax-vmm -p virtax-cli >"$1"
}

mapfile -t FILES < <(list_patches)
cd "$CHECKOUT"
apply_patches "${FILES[@]}"
MESSAGES=$(mktemp); trap 'rm -f "$MESSAGES"' EXIT
build "$MESSAGES"
for program in "${PROGRAMS[@]}"; do install -m 0755 "target/release/$program" "$OUT/$program"; done
COMMIT=$(git -C "$ROOT" rev-parse HEAD)
python3 "$ROOT/scripts/build-note.py" "$OUT" "$MESSAGES" "$PINNED" "$COMMIT" "${FILES[@]}"
