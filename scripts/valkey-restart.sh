#!/usr/bin/env bash
# The rival of our method: a new Valkey cluster for each case, in containers and
# without Virtax. Case "none" cuts no link, case N cuts link N. Prints one JSON
# line a case. usage: valkey-restart.sh PARALLEL CASE...
set -euo pipefail
cd "$(dirname "$0")/.."
PARALLEL=${1:?parallel}; shift
sudo modprobe -a ip_tables iptable_filter ipt_REJECT
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
cp demo/valkey/* demo/qpu.py "$FILES/"
docker build -q -t valkey-case "$FILES" >&2
export OUT=${OUT:-$FILES}
# shellcheck disable=SC2016 # $1 belongs to the inner shell
printf '%s\n' "$@" | scripts/cpu-seconds.sh "$OUT/restart-cost.json" xargs -P "$PARALLEL" -I{} \
  sh -c 'docker run --rm --cap-add NET_ADMIN valkey-case python3 /opt/valkey/cluster.py given $(echo "$1" | sed s/none//)' x {}
