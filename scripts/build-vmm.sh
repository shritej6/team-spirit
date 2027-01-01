#!/usr/bin/env bash
# Builds Virtax's machine monitor v0.1.29 with our patches, on Linux with KVM.
# usage: build-vmm.sh VIRTAX_CHECKOUT
# Needs Rust 1.100, Zig 0.17.1 and the headers of the running kernel. The
# checkout is reset: keep no work of your own in it.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
CHECKOUT=$(cd "$1" && pwd)
PATCHES=$(cd "$(dirname "$0")/../virtax/patches" && pwd)
PINNED=9b72aa87b587c453deee2bed14985a1e7dbb6124
cd "$CHECKOUT"
git cat-file -e "$PINNED^{commit}" || { echo "the checkout lacks Virtax v0.1.29 ($PINNED)" >&2; exit 1; }
git checkout -q --force --detach "$PINNED"
git clean -fdq
git apply --index "$PATCHES"/*.patch
cargo build --locked --release -p virtax-vmm
echo "$CHECKOUT/target/release/virtax-vmm"
