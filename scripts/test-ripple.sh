#!/usr/bin/env bash
# Tests Ripple, the patch 0021 of Virtax v0.1.29, on this computer and without a cluster.
# usage: test-ripple.sh VIRTAX_CHECKOUT stock|ours|fault|record|forgotten
#   stock      the network programs of Virtax as released: its own tests must pass here first
#   ours       the same with our patches, and our tests: does the kernel take the programs,
#              and what do they do with a copy's packets? These three run tests as root.
#   fault      ours without the check that keeps a copy's packets inside: our tests must notice
#   record     the cluster's log and the worker: a machine that a copy reached joins, or the
#              change is given up. Without root.
#   forgotten  the log without the note of what a copy reached: our tests must notice
# Needs the tools of install-change-tools.sh on PATH. The checkout is reset: keep no work of
# your own in it. Virtax's own limits for the size of each program are left as they are.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PATCHES=("$ROOT"/virtax/patches/*.patch "$ROOT"/virtax/change/*.patch)
NOTE="state.update::<Changes, _>(&id, |row| row.asked.push(asked));"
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
  uname -r
  run test loads --nocapture
  run test programs
  run lib virtax_network
}

case "$2" in
stock) fresh; all ;;
ours) fresh "${PATCHES[@]}"; all ;;
fault)
  fresh "${PATCHES[@]}"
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
record)
  fresh "${PATCHES[@]}"
  cargo test --locked -p virtax-cluster --lib -- change::
  cargo test --locked -p virtax-worker ripple
  SAID=$(cargo clippy --locked -p virtax-cluster -p virtax-network -p virtax-worker 2>&1) || { echo "$SAID"; exit 1; }
  # Only what is ours: the other parts have tests of their own.
  ! grep -E -B4 -A12 -- '--> .*(join|ripple|wanted)\.rs' <<<"$SAID" || { echo "a lint in our files" >&2; exit 1; }
  ;;
forgotten)
  fresh "${PATCHES[@]}"
  [ "$(grep -cF "$NOTE" cluster/src/apply/change/join.rs)" = 1 ] || { echo "the note is not where it was" >&2; exit 1; }
  sed -i "s/row\.asked\.push(asked)/drop((row, asked))/" cluster/src/apply/change/join.rs
  if SAID=$(cargo test --locked -p virtax-cluster --lib -- join_tests 2>&1); then
    echo "no test noticed the planted fault" >&2; exit 1
  fi
  for test in nobody_acts_on a_chain_of_ten while_the_change_commits; do
    grep -q "^test .*$test.* FAILED$" <<<"$SAID" || { echo "$SAID"; echo "the tests did not fail as planned" >&2; exit 1; }
  done
  echo "the tests noticed the planted fault"
  ;;
*) grep -om1 "usage: .*" "$0" >&2; exit 2 ;;
esac
