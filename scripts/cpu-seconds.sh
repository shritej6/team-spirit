#!/usr/bin/env bash
# Runs a command and writes how long it took, and how many seconds of processor
# time this whole server spent meanwhile, as JSON to FILE.
# usage: cpu-seconds.sh FILE COMMAND...
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
OUT=${1:?file}; shift
# The first line of /proc/stat: user, nice, system, irq, softirq and steal. Waiting is not in it.
busy() { awk -v hz="$(getconf CLK_TCK)" '/^cpu /{ print ($2 + $3 + $4 + $7 + $8 + $9) / hz }' /proc/stat; }
CPU=$(busy); START=$(date +%s%N)
"$@"
awk -v a="$CPU" -v b="$(busy)" -v ns=$(($(date +%s%N) - START)) \
  'BEGIN { printf "{\"seconds\": %.1f, \"processor_seconds\": %.1f}\n", ns / 1e9, b - a }' >"$OUT"
