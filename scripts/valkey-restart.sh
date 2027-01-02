#!/usr/bin/env bash
# The rival of our method: a new Valkey cluster for each case, in containers and
# without Virtax. The cases are the likeliest ones, the same that the engine
# picks. Prints one JSON line a case. usage: valkey-restart.sh CASES PARALLEL
# Needs Linux with Docker and sudo. OUT, a folder, gets restart-cost.json.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
CASES=${1:?cases}; PARALLEL=${2:?parallel}
sudo modprobe -a ip_tables iptable_filter ipt_REJECT
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
cp demo/valkey/* demo/qpu.py "$FILES/"
docker build -q -t valkey-case "$FILES" >&2
export OUT=${OUT:-$FILES}
python3 - "$CASES" >"$FILES/cases" <<'P'
import sys
from fractions import Fraction
from itertools import islice
from engine.draws import Model
for pattern in islice(Model((Fraction(1, 100),) * 20).patterns(), int(sys.argv[1])):
    print(pattern.text)
P
# shellcheck disable=SC2016 # $1 belongs to the inner shell
scripts/cpu-seconds.sh "$OUT/restart-cost.json" xargs -P "$PARALLEL" -I{} \
  sh -c 'docker run --rm --cap-add NET_ADMIN valkey-case python3 /opt/valkey/cluster.py given $(echo "$1" | sed "s/none//; s/,/ /g")' x {} <"$FILES/cases"
