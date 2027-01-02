#!/usr/bin/env bash
# Builds Virtax's machine monitor v0.1.29 with our patches, on Linux with KVM.
# usage: build-vmm.sh VIRTAX_CHECKOUT [MORE_PATCHES...]   more: for trials alone
# PATCHES is another folder of patches, for a comparison.
# Needs Rust 1.100, Zig 0.17.1 and the headers of the running kernel. The
# checkout is reset: keep no work of your own in it. Prints the path of the
# built monitor as its last line.
set -euo pipefail
CHECKOUT=$(cd "${1:?usage: build-vmm.sh VIRTAX_CHECKOUT}" && pwd); shift
MORE=(); for patch; do MORE+=("$(realpath "$patch")"); done
PATCHES=$(cd "${PATCHES:-$(dirname "$0")/../virtax/patches}" && pwd)
PINNED=9b72aa87b587c453deee2bed14985a1e7dbb6124
cd "$CHECKOUT"
git cat-file -e "$PINNED^{commit}" || { echo "the checkout lacks Virtax v0.1.29 ($PINNED)" >&2; exit 1; }
git checkout -q --force --detach "$PINNED"
git clean -fdq
git apply --index "$PATCHES"/*.patch "${MORE[@]}"
cargo build --locked --release -p virtax-vmm
echo "$CHECKOUT/target/release/virtax-vmm"
