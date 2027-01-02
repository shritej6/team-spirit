#!/usr/bin/env bash
# The lints and the format checks of Virtax itself, on Virtax with our patches. The commands are
# those of its `check`, where a warning is an error too. Here a warning does not stop the work,
# since it would hide the packages that need the one that has it: all are shown, then it fails.
# usage: lint-change.sh VIRTAX_CHECKOUT
# Needs the tools of install-change-tools.sh on PATH. Leaves out what we do not touch: the
# kernels and the module of the guest's kernel, the Python part, and the builds for macOS,
# Windows and arm64.
set -euo pipefail
[ $# = 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECKOUT=$(cd "$1" && pwd)
. "$ROOT/scripts/change-patches.sh"
export CARGO_BUILD_WARNINGS=warn CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0
RED=()
SAID=$(mktemp); trap 'rm -f "$SAID"' EXIT
look() { # command...
  echo "== $*"
  "$@" 2>&1 | tee "$SAID" || { RED+=("$*"); return 0; }
  ! grep -qE '^warning: .* generated [0-9]+ warning' "$SAID" || RED+=("$*, by a warning")
}

mapfile -t FILES < <(list_patches)
cd "$CHECKOUT"
apply_patches "${FILES[@]}"
[ -n "$(git status --porcelain)" ] || { echo "no patch is in the checkout: nothing of ours to look at" >&2; exit 1; }
look cargo fmt --all --check
# The programs in the kernel have a workspace and a Rust of their own.
for part in worker/ebpf ingress/ebpf ingress/ebpf/single-node; do
  cd "$CHECKOUT/$part"
  echo "in $part"
  look cargo fmt --check
  look cargo clippy --locked --release
done
cd "$CHECKOUT"
look cargo clippy --locked --workspace --exclude virtax-guest-module --all-targets --keep-going
look cargo clippy --locked --package virtax-cluster --features counted --all-targets --keep-going
[ "${#RED[@]}" = 0 ] || { printf 'FAIL: %s\n' "${RED[@]}" >&2; exit 1; }
echo "PASS: Virtax's own lints find nothing in our change"
