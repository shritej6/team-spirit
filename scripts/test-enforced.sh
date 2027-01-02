#!/usr/bin/env bash
# Tests that a worker and an ingress node of Virtax v0.1.29 say that a change is in force only
# after they read it back from the kernel, and that control names each node that has not said it.
# No cluster and no machine: the real programs for the network, in the kernel of this computer.
# usage: test-enforced.sh VIRTAX_CHECKOUT ours|fault
#   ours   with our patches: all tests must pass
#   fault  ours, but each node counts the position of the log that it has read, and not the one
#          in force: our tests must notice, for the worker and for the ingress node. Then
#          ours, but a worker never looks for a machine of the change among those without a tap
# Needs the tools of install-change-tools.sh on PATH, and root. The checkout is reset: keep no
# work of your own in it.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECK="match holds() {"
FAULT="match Ok::<_, Error>(Holds::All) {"
TAPS="find(|net| is_asked(asked, net))"
PLACES=(worker/bin/src/applied.rs ingress/bin/src/cluster.rs)
cd "$1"

fresh() {
  git checkout -q --force --detach v0.1.29
  git clean -fdq
  git apply --index "$ROOT"/virtax/patches/*.patch "$ROOT"/virtax/change/{0010-seams,0022-enforced}.patch
}
build() { # package, then --lib or --bins: prints the program with its tests
  cargo test --locked -p "$@" --no-run --message-format=json-render-diagnostics |
    jq -r 'select(.executable != null) | .executable' | tail -1
}
# Runs the tests whose names have PART, and fails when they are not as many as they should be:
# a name that changed must not look like a test that passed.
run() { # how many, who runs it, program, part of the names, then arguments of the tests
  local many=$1 who=$2 program=$3 part=$4 said; shift 4
  said=$("$who" "$program" "$part" "$@" 2>&1) || { echo "$said"; return 1; }
  echo "$said"
  grep -q "^test result: ok. $many passed" <<<"$said" || { echo "not $many tests: $part" >&2; return 1; }
}
as_root() { sudo -n "$@"; }
plant() {
  local place
  for place in "${PLACES[@]}"; do
    [ "$(grep -cF "$CHECK" "$place")" = 1 ] || { echo "the check is not where it was in $place" >&2; exit 1; }
    sed -i "s/$CHECK/$FAULT/" "$place"
  done
}
notices() { # who runs it, program, name of the test
  local said
  if said=$("$1" "$2" "$3" --include-ignored 2>&1); then
    echo "$3 did not notice the planted fault" >&2; exit 1
  fi
  grep -q "^test .*$3 \.\.\. FAILED" <<<"$said" || { echo "$said"; echo "$3 did not run" >&2; exit 1; }
  echo "$3 noticed the planted fault"
}

uname -r
fresh
case "$2" in
ours)
  CLUSTER=$(build virtax-cluster --lib)
  run 7 env "$CLUSTER" change_confirm::
  WORKER=$(build virtax-worker --bins)
  run 4 env "$WORKER" applied::tests::
  INGRESS=$(build virtax-ingress --lib)
  run 2 env "$INGRESS" confirmed_tests::
  NETWORK=$(build virtax-network --lib)
  run 1 env "$NETWORK" tests::holds::
  run 5 as_root "$NETWORK" tests::holds:: --ignored --test-threads=1
  run 3 as_root "$WORKER" rebooted:: --ignored --test-threads=1
  ;;
fault)
  plant
  WORKER=$(build virtax-worker --bins)
  INGRESS=$(build virtax-ingress --lib)
  notices env "$WORKER" applied::tests::a_position_is_in_force_only_when_the_kernel_holds_it
  notices env "$INGRESS" confirmed_tests::a_position_is_in_force_only_when_the_kernel_holds_it
  notices as_root "$WORKER" as_root_a_position_is_said_only_while_the_kernel_sends_to_the_machine
  fresh
  [ "$(grep -cF "$TAPS" "${PLACES[0]}")" = 1 ] || { echo "the look for taps is not where it was" >&2; exit 1; }
  sed -i "s/$TAPS/find(|_| false)/" "${PLACES[0]}"
  WORKER=$(build virtax-worker --bins)
  notices env "$WORKER" applied::tests::a_net_without_a_tap_matters_only_to_its_own_change
  ;;
*) grep -om1 "usage: .*" "$0" >&2; exit 2 ;;
esac
