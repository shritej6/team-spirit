#!/usr/bin/env bash
# Needs a cluster on x86-64 with our monitor. DATA is a folder such as results/ibm-simulated.
# Every different outcome of IBM measurement records, each read and judged in
# its own copy of a machine. Only this classical program is copied, never the
# quantum computer. A second program (ibm/reference.py) must find the same
# verdict and share for each world. The checker counts the shots again and
# repeats each world without Virtax. Leaves summary.json, which says whether the
# records are physical or simulated, and one export for each circuit, in OUT.
# usage: test-ibm.sh PATH_TO_QPU_KO DATA OUT PARALLEL
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=${1:?driver}; DATA=${2:?data set}; OUT=${3:?folder}; PARALLEL=${4:?parallel}
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
mkdir -p "$OUT" "$WORK/disk/ibm" "$WORK/disk/demo" "$WORK/runs"
read -r SOURCE CIRCUITS <<<"$(python3 -m ibm.prepare "$DATA" "$WORK/disk/records")"
[ -n "$CIRCUITS" ] || { echo "FAIL: $DATA cannot be used" >&2; exit 1; }
echo "the records in $DATA are $SOURCE" >&2
cp ibm/{__init__,decode,world}.py "$WORK/disk/ibm/"; cp demo/qpu.py "$WORK/disk/demo/"
# The last command fails here, not in every world, when the program cannot run.
INSTALLED=$(scripts/make-disk.sh ibm "$PYTHON_SLIM" "$WORK/disk" '
  cd /opt; echo "{\"outcome\": 0}" | python3 -m ibm.world /opt/records/bell')
cat >"$WORK/program.sh" <<'P'
cd /opt && exec python3 -m ibm.world "/opt/records/$1" /dev/qpu0
P

judged() { # circuit: one JSON object, after every check
  local runs="$WORK/runs" records="$WORK/disk/records/$1" machine expected
  BOOT_DISK=$(vx disk copy "$INSTALLED" --name "ibm-$1-$$" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  export BOOT_DISK MEMORY=256M
  machine=$(scripts/start-machine.sh "ibm-$1-$$" "$MODULE" "$WORK/program.sh" "$1")
  scripts/explore.sh "$machine" "$runs" "$1" --models "$records/models.json" \
    --worlds 1000 --parallel "$PARALLEL" --world-seconds 60
  expected=$(python3 -m ibm.reference "$DATA/original.json" "$1" "$runs/$1.worlds")
  python3 -m checker --repeat 1 --models "$records/models.json" --records "shots=$records/records.txt" \
    "$runs/$1.worlds" -- python3 -m ibm.world "$records" >"$runs/$1.repeated"
  jq -e --arg f "$expected" '.failed == $f and .unknown == "0"' "$runs/$1.json" >/dev/null ||
    { echo "FAIL: $1: not the second program's failure rate, $expected" >&2; return 1; }
  cp "$runs/$1.worlds" "$OUT/$1.jsonl"
  jq -n --arg circuit "$1" --arg expected "$expected" --slurpfile found "$runs/$1.json" \
    --slurpfile repeated "$runs/$1.repeated" --arg seconds "$(cat "$runs/$1.seconds")" '{circuit: $circuit,
      failed: $found[0].failed, unknown: $found[0].unknown, failed_by_second_program: $expected,
      worlds: $found[0].worlds, worlds_repeated_without_virtax: $repeated[0].repeated,
      seconds: ($seconds | tonumber)}'
}

for circuit in $CIRCUITS; do judged "$circuit" >"$WORK/runs/$circuit.judged"; done
vx disk remove "$INSTALLED" >/dev/null
# shellcheck disable=SC2046,SC2086 # the names are words
jq -s --arg source "$SOURCE" --argjson parallel "$PARALLEL" --arg run "${RUN_LINK:-}" \
  --arg sum "$(sha256sum "$DATA/original.json" | cut -d' ' -f1)" '{source: $source,
    what: "the classical program that reads the records ran in Virtax machines (nested); the quantum computer did not",
    original_sha256: $sum, run: $run, parallel: $parallel, circuits: .}' \
  $(printf "$WORK/runs/%s.judged " $CIRCUITS) | tee "$OUT/summary.json"
