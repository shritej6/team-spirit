#!/usr/bin/env bash
# Builds the five programs of Virtax v0.1.29 that our change touches, with our patches, from
# one checkout: control, worker, ingress, monitor and vx. All come from one build, because
# Virtax refuses to trust a cluster whose programs were built from different sources.
# usage: build-change.sh VIRTAX_CHECKOUT OUTPUT_FOLDER
# Needs the tools of install-change-tools.sh on PATH. The checkout is reset: keep no work of
# your own in it. Writes build.json beside the programs: what was built, and from what.
# PATCHES names other folders of patches, separated by spaces. They go on in this order.
# OUR_COMMIT names our commit where this folder is a copy without Git.
# Not the release build of Virtax: no optimisation across crates, so that it ends in minutes.
# Do not compare its speed with Virtax's own programs.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECKOUT=$(cd "$1" && pwd)
mkdir -p "$2"; OUT=$(cd "$2" && pwd)
PROGRAMS=(virtax-control virtax-worker virtax-ingress virtax-vmm vx)

. "$ROOT/scripts/change-patches.sh"
build() { # file for cargo's messages
  CARGO_INCREMENTAL=0 CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 \
    VIRTAX_RELEASE=0.1.29 VIRTAX_COMMIT=$PINNED \
    cargo build --release --locked --message-format=json-render-diagnostics \
    -p virtax-control -p virtax-worker -p virtax-ingress -p virtax-vmm -p virtax-cli >"$1"
}

mapfile -t FILES < <(list_patches)
cd "$CHECKOUT"
apply_patches "${FILES[@]}"
python3 "$ROOT/scripts/keep-times.py" restore "$CHECKOUT"
MESSAGES=$(mktemp); trap 'rm -f "$MESSAGES"' EXIT
build "$MESSAGES"
python3 "$ROOT/scripts/keep-times.py" save "$CHECKOUT"
for program in "${PROGRAMS[@]}"; do install -m 0755 "target/release/$program" "$OUT/$program"; done
COMMIT=${OUR_COMMIT:-$(git -C "$ROOT" rev-parse HEAD)}
python3 "$ROOT/scripts/build-note.py" "$OUT" "$MESSAGES" "$PINNED" "$COMMIT" "${FILES[@]}"
