#!/usr/bin/env bash
# Tests the network programs of Virtax v0.1.29 in the kernel of this computer, as root and
# without a cluster: does the kernel take them, and what do they do with a copy's packets?
# usage: test-ripple.sh VIRTAX_CHECKOUT stock|ours|fault
#   stock  Virtax as released: its own tests must pass here first
#   ours   with our patches: the same tests, and ours
#   fault  ours without the check that keeps a copy's packets inside: our tests must notice
# Needs the tools of install-change-tools.sh on PATH. The checkout is reset: keep no work of
# your own in it. Virtax's own limits for the size of each program are left as they are.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECK="if scope::is_private(tap.vni) {"
cd "$1"

fresh() { # patches
  git checkout -q --force --detach v0.1.29
  git clean -fdq
  [ $# = 0 ] || git apply --index "$@"
}
run() { # target of cargo, its name, then arguments of the tests
  local kind=$1 name=$2 program; shift 2
  local target=(--test "$name"); [ "$kind" = test ] || target=(--lib)
  program=$(cargo test --locked -p virtax-network "${target[@]}" --no-run --message-format=json-render-diagnostics |
    jq -r 'select(.executable != null) | .executable' | tail -1)
  sudo -n "$program" --ignored "$@"
}
all() {
  run test loads --nocapture
  run test programs
  run lib virtax_network
}

uname -r
case "$2" in
stock) fresh; all ;;
ours) fresh "$ROOT"/virtax/patches/*.patch "$ROOT"/virtax/change/0021-ripple.patch; all ;;
fault)
  fresh "$ROOT"/virtax/patches/*.patch "$ROOT"/virtax/change/0021-ripple.patch
  [ "$(grep -cF "$CHECK" worker/ebpf/src/connected.rs)" = 1 ] || { echo "the check is not where it was" >&2; exit 1; }
  sed -i "s/$CHECK/if false \&\& ${CHECK#if }/" worker/ebpf/src/connected.rs
  if SAID=$(run test programs a_copy_reaches_nothing_outside_its_change a_machine_that_a_copy_sends_to 2>&1); then
    echo "no test noticed the planted fault" >&2; exit 1
  fi
  # Both fail because the packet was treated another way: not at the build, or at the loading.
  # 34 is the reason "wanted by a copy" and 35 "outside the change", in Virtax's list of reasons.
  for reason in 34 35; do
    grep -qx " right: $reason" <<<"$SAID" || { echo "$SAID"; echo "the tests did not fail as planned" >&2; exit 1; }
  done
  echo "both tests noticed the planted fault"
  ;;
*) grep -om1 "usage: .*" "$0" >&2; exit 2 ;;
esac
