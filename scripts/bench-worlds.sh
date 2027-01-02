#!/usr/bin/env bash
# Counts how many worlds a minute the engine runs from one DRAW, and checks its
# range against the exact failure rate. Prints one JSON object. Exit code 1 when the
# range does not hold the exact rate, or when a world has no verdict.
# Needs a cluster on x86-64 with our monitor, because each world is a real copy.
# usage: [OUT=DIRECTORY] bench-worlds.sh PATH_TO_QPU_KO WORLDS PARALLEL [ENGINE_OPTION...]
# The ledger and its worlds are kept in OUT, if that is given.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; WORLDS=${2:?worlds}; PARALLEL=${3:?parallel}; shift 3
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
if [ -n "${OUT:-}" ]; then WORK=$OUT; else WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT; fi
python3 demo/vote/models.py model >"$WORK/models.json"
MACHINE=$(scripts/start-machine.sh "vote-$$" "$MODULE" demo/vote/program.sh)
scripts/explore.sh "$MACHINE" "$WORK" vote --models "$WORK/models.json" --worlds "$WORLDS" --parallel "$PARALLEL" "$@"
# The true failure rate is between `failed` and `failed` + `unknown`. Fractions keep it exact.
python3 - "$WORK/vote.json" "$(python3 demo/vote/models.py exact)" "$(cat "$WORK/vote.seconds")" "$PARALLEL" <<'P'
import json, os, platform, sys
from fractions import Fraction
result = json.load(open(sys.argv[1]))
exact, seconds = Fraction(sys.argv[2]), float(sys.argv[3])
ended = sum(result["worlds"].get(state, 0) for state in ("passed", "failed"))
low, high = Fraction(result["failed"]), Fraction(result["failed"]) + Fraction(result["unknown"])
print(json.dumps({
    "worlds_with_a_verdict": ended, "seconds": seconds,
    "worlds_a_minute": round(60 * ended / seconds, 1), "parallel": int(sys.argv[4]),
    "states": result["worlds"], "failure_rate_at_least": float(low),
    "failure_rate_at_most": float(high), "exact_failure_rate": float(exact),
    "range_holds_the_exact_rate": low <= exact <= high,
    "host": {"cpus": os.cpu_count(), "kernel": platform.release(), "github_runner": "GITHUB_ACTIONS" in os.environ}}, indent=2))
sys.exit(0 if low <= exact <= high else 1)
P
scripts/all-ended.sh "$WORK/vote.json" "$WORLDS"
