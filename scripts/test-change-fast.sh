#!/usr/bin/env bash
# The tests that need no virtual machine, of the parts of Virtax that our patches change.
# Runs Virtax's own tests of these parts too, so a patch that breaks an old promise is seen.
# usage: test-change-fast.sh VIRTAX_CHECKOUT
# Needs the tools of install-change-tools.sh, and sudo for the tests of the network in the kernel.
# Without any *.tests file the whole part is tested. Each line `PACKAGE WORD` in a file
# virtax/change/*.tests asks for only the tests with that word in their name, for that package.
# A word can hide a test of Virtax that we made red, so the joined tree is tested without them:
# ONLY="PACKAGE..." tests all of these packages, and no others. PATCHES=/none tests Virtax as it is.
set -euo pipefail
[ $# = 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd)
CHECKOUT=$(cd "$1" && pwd)
. "$ROOT/scripts/change-patches.sh"
export CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0

packages() { # the packages whose files the patches in virtax/change touch
  local map="cluster/=virtax-cluster control/bin/=virtax-control worker/bin/=virtax-worker
    worker/network/=virtax-network worker/ebpf/=virtax-network ingress/bin/=virtax-ingress
    ingress/ebpf/=virtax-network worker/vmm/=virtax-vmm cli/=virtax-cli worker/storage/=virtax-storage
    control/api/=virtax-control-api client/=virtax-client sdk/rust/=virtax
    worker/network/maps/=virtax-network-maps cluster/protocol/=virtax-cluster-proto"
  local pair
  for pair in $map; do
    ! grep -qE "^(---|\+\+\+) [ab]/${pair%%=*}" "${FILES[@]}" || echo "${pair#*=}"
  done | sort -u
}
words() { [ -n "${ONLY:-}" ] || cat "$ROOT"/virtax/change/*.tests 2>/dev/null | awk -v p="$1" '$1 == p {print $2}' || true; }
as_root() { # package, filter: Virtax marks the tests that need root as ignored
  local program red=0
  # bash does not stop at a failure in here, as the caller asks for the result.
  cargo test --locked -p "$1" --no-run --message-format=json |
    jq -r 'select(.profile.test? and .executable) | .executable' >"$CHECKOUT/target/as-root.txt" || return 1
  while read -r program; do
    sudo -n "$program" --ignored ${2:+"$2"} </dev/null || red=1
  done <"$CHECKOUT/target/as-root.txt"
  return "$red"
}

# The tests of ingress listen on ports 53, 80 and 443 as an ordinary user, as Virtax's check asks.
low_ports() {
  [ "$(cat /proc/sys/net/ipv4/ip_unprivileged_port_start)" -gt 53 ] || return 0
  sudo -n sysctl -q -w net.ipv4.ip_unprivileged_port_start=0
}

low_ports
mapfile -t FILES < <(list_patches)
cd "$CHECKOUT"
apply_patches "${FILES[@]}"
mapfile -t FILES < <(printf '%s\n' "${FILES[@]}" | grep /change/ || true)
if [ "${#FILES[@]}" = 0 ]; then echo "no patch in virtax/change yet: the log's own tests"; PARTS=(virtax-cluster)
else mapfile -t PARTS < <(packages); fi
[ -z "${ONLY:-}" ] || read -ra PARTS <<<"$ONLY"
echo "parts: ${PARTS[*]}"
python3 "$ROOT/scripts/keep-times.py" restore "$CHECKOUT"
# A test of the log reads the tree of all crates offline, also of those that these parts do not need.
cargo fetch --locked
cargo fmt --all --check || { echo "FAIL: cargo fmt" >&2; exit 1; }
cargo test --locked --no-run "${PARTS[@]/#/-p}"
python3 "$ROOT/scripts/keep-times.py" save "$CHECKOUT"
# A red part does not hide the others: all of them run, and the red ones are named at the end.
RED=()
for part in "${PARTS[@]}"; do
  mapfile -t WORDS < <(words "$part")
  echo "== $part: ${WORDS[*]:-all tests}"
  cargo test --locked --no-fail-fast -p "$part" -- "${WORDS[@]}" || RED+=("$part")
  case $part in
  virtax-network) as_root "$part" "" || RED+=("$part as root") ;;
  virtax-worker) as_root "$part" as_root || RED+=("$part as root") ;;
  esac
done
[ "${#RED[@]}" = 0 ] || { printf 'FAIL: %s\n' "${RED[@]}" >&2; exit 1; }
echo "PASS: ${PARTS[*]}"
