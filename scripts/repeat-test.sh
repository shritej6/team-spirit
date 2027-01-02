#!/usr/bin/env bash
# Runs one test of Virtax again and again, alone and beside busy programs, with our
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
[ "$("$PROGRAM" --exact "$TEST" --list | grep -c ': test$')" = 1 ] || { echo "there is no test $TEST" >&2; exit 1; }
rounds() { # name, how many
  local red=0 round start
  for round in $(seq "$2"); do
    start=$EPOCHREALTIME
    if "$PROGRAM" --exact "$TEST" >said.txt 2>&1; then echo "$1 $round ok $(bc <<<"$EPOCHREALTIME - $start")"
    else red=$((red + 1)); echo "$1 $round RED $(bc <<<"$EPOCHREALTIME - $start")"; tail -60 said.txt | cut -c1-400; fi
  done
  echo "RESULT up to $UP_TO, $1: $red of $2 red"
}
rounds alone 40
BUSY=(); for _ in $(seq 16); do (while :; do :; done) & BUSY+=($!); done
trap 'kill "${BUSY[@]}" 2>/dev/null || true' EXIT
rounds busy 40
