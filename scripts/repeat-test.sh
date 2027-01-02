#!/usr/bin/env bash
# Runs one test of Virtax ROUNDS times beside its NEIGHBOURS and LOOPS busy programs, with our
# patches up to a number. So a test that is red now and then gets a share, and an owner.
# usage: repeat-test.sh VIRTAX_CHECKOUT HIGHEST_PATCH_NUMBER TEST PACKAGE TARGET..., number 0000 for
# plain Virtax. TARGET is what cargo calls the program of the test: --bin NAME, --test NAME or --lib.
set -euo pipefail
[ $# -ge 5 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROOT=$(cd "$(dirname "$0")/.." && pwd) CHECKOUT=$(cd "$1" && pwd) UP_TO=$2 TEST=$3 PACKAGE=$4; shift 4
. "$ROOT/scripts/change-patches.sh"
export CARGO_INCREMENTAL=0 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_TEST_DEBUG=0
FILES=()
while read -r file; do
  number=$(basename "$file"); [[ "${number%%-*}" > "$UP_TO" ]] || FILES+=("$file")
done < <(list_patches)
cd "$CHECKOUT"
apply_patches "${FILES[@]}"
echo "patches: ${#FILES[@]}"; printf '%s\n' "${FILES[@]##*/}"
read -r PROGRAM MANIFEST < <(cargo test --locked -p "$PACKAGE" "$@" --no-run --message-format=json |
  jq -r 'select(.profile.test? and .executable) | "\(.executable) \(.manifest_path)"')
[ -x "$PROGRAM" ] || { echo "the test was not built" >&2; exit 1; }
cd "$(dirname "$MANIFEST")" # as cargo does
# The tests of ingress listen on ports below 1024 as an ordinary user, as Virtax's check asks.
sudo -n sysctl -q -w net.ipv4.ip_unprivileged_port_start=0
# AS_ROOT=1 is for the tests that Virtax marks as ignored because they need root.
RUN=("$PROGRAM"); [ -z "${AS_ROOT:-}" ] || RUN=(sudo -n "$PROGRAM" --ignored)
BUSY=(); for _ in $(seq "$LOOPS"); do (while :; do :; done) & BUSY+=($!); done
trap 'kill "${BUSY[@]}" 2>/dev/null || true' EXIT
[ "$("${RUN[@]}" --exact "$TEST" --list | grep -c ': test$')" = 1 ] || { echo "there is no test $TEST" >&2; exit 1; }
# Some tests are red only beside their neighbours, so all tests with NEIGHBOURS in the name run
# together, and only the one that is asked about is judged.
RED=0
for ROUND in $(seq "$ROUNDS"); do
  "${RUN[@]}" "$NEIGHBOURS" >said.txt 2>&1 || true
  if grep -qF "test $TEST ... ok" said.txt; then continue; fi
  RED=$((RED + 1)); echo "round $ROUND RED"; grep -A2 "panicked at" said.txt || tail -20 said.txt
done
echo "RESULT up to $UP_TO: $RED of $ROUNDS red"
