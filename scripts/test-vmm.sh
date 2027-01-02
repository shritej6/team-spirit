#!/usr/bin/env bash
# Needs Linux with KVM, sudo, and the tools of install-build-tools.sh. Needs no cluster.
# Tests the patched monitor: the quantum device in real KVM machines, then the
# monitor's own ordinary suite. usage: test-vmm.sh PATCHED_VIRTAX_CHECKOUT
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$1"
[ -d worker/vmm/src/vm/virtio/quantum ] || { echo "the checkout is not patched" >&2; exit 1; }
PROGRAM=$(cargo test --locked -p virtax-vmm --lib --no-run --message-format=json |
  jq -r 'select(.executable != null and .target.name == "virtax_vmm") | .executable' | tail -1)
cd worker/vmm
# These tests start machines, so they need root and are ignored in an ordinary run.
sudo "$PROGRAM" virtio::quantum --include-ignored
"$PROGRAM"
