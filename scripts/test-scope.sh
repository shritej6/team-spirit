#!/usr/bin/env bash
# Tests the private scope of a change: a copy has the address of its original, needs no fabric,
# and nothing of it gets out. No cluster and no machine. Virtax v0.1.29 with our patches.
# usage: test-scope.sh VIRTAX_CHECKOUT ours|kernel|faults
#   ours    the rules of the cluster, the routes and the names of a worker
#   kernel  the network programs with real packets, as root, on a kernel with geneve and vxlan
#   faults  plants wrong changes, one at a time: the tests of `ours` must notice each
# Needs the tools of install-change-tools.sh on PATH. The checkout is reset: keep no work of
# your own in it.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$1"

fresh() {
  git checkout -q --force --detach v0.1.29
  git clean -fdq
  git apply --index "$ROOT"/virtax/patches/*.patch "$ROOT"/virtax/change/*.patch
}
run() { # package, then arguments of cargo test. Fails too when no test ran.
  local said; said=$(mktemp)
  if cargo test --locked -p "$@" 2>&1 | tee "$said" && grep -q "test result: ok. [1-9]" "$said"; then
    rm "$said"
  else
    rm "$said"; return 1
  fi
}
cluster() { run virtax-cluster --lib fabric_tests; }
worker() { run virtax-worker --bin virtax-worker dns:: -- net::; }
kernel() { # a copy's packets and its names, and the stock tests of the devices for names
  local test all
  test=$(cargo test --locked -p virtax-network --lib --no-run --message-format=json-render-diagnostics |
    jq -r 'select(.executable != null) | .executable' | tail -1)
  all=$("$test" --list --ignored)
  grep -q "boundary::private::.*: test" <<<"$all" && grep -q "naming::private::.*: test" <<<"$all" || return 1
  sudo -n "$test" --ignored boundary::private naming::
}
fault() { # what, file, from, to, the tests that must notice
  [ "$(grep -cF -- "$3" "$2")" = 1 ] || { echo "$1: the line is not where it was" >&2; exit 1; }
  FROM=$3 TO=$4 perl -0pi -e 's/\Q$ENV{FROM}\E/$ENV{TO}/' "$2"
  if SAID=$("$5" 2>&1); then echo "no test noticed: $1" >&2; exit 1; fi
  git checkout -q -- "$2" # the patched file again, which is in the index
  grep -q "test result: FAILED" <<<"$SAID" || { echo "$SAID"; echo "$1: no test ran" >&2; exit 1; }
  echo "noticed: $1"
}

case "$2" in
ours) fresh; cluster; worker ;;
kernel) fresh; kernel ;;
faults)
  fresh
  fault "the gate is open at the start" worker/bin/src/net.rs \
    "true => Egress::Nothing," "true => egress(net.egress.as_ref())," worker
  fault "a copy asks outside for a name" worker/bin/src/dns.rs \
    "_ if directory.private_names(scope).is_some() => Reply::Silence," "" worker
  fault "a copy's question is heard as its original's" worker/bin/src/dns.rs \
    "String::from(virtax_network::DEVICE)" "String::new()" worker
  fault "a copy's names are heard by all" worker/bin/src/dns.rs \
    "Scope::Evpn(vni) if crate::net::private(state, net) => {" "Scope::Evpn(vni) if false => {" worker
  fault "the name of a held machine is gone" worker/bin/src/dns.rs \
    "machine.change.is_some() || machine.opening.is_some()," "false," worker
  fault "a private scope needs the fabric" cluster/src/apply/place.rs \
    "true => Self::Private," "true => Self::Fabric," cluster
  fault "a network takes a number kept for copies" cluster/src/apply.rs \
    "fabric::not_private(state, evpn)?;" "" cluster
  fault "the device for a copy's names has no address" worker/network/src/naming.rs \
    "netlink.add_address(index, gateway)?;" "let _ = gateway;" kernel
  ;;
*) grep -om1 "usage: .*" "$0" >&2; exit 2 ;;
esac
