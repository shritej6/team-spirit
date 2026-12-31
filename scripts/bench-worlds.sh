#!/usr/bin/env bash
# Counts how many worlds a minute the engine runs from one DRAW, and checks its
# range against the exact failure rate. Prints one JSON object.
# usage: bench-worlds.sh PATH_TO_QPU_KO WORLDS PARALLEL
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
MODULE=${1:?driver}; WORLDS=${2:?worlds}; PARALLEL=${3:?parallel}
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
python3 demo/vote/models.py model >"$WORK/models.json"
MACHINE=$(scripts/start-machine.sh "vote-$$" "$MODULE" demo/vote/program.sh)
START=$(date +%s.%N)
# shellcheck disable=SC2024 # the results are to be this user's files
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine explore --ledger "$WORK/vote.db" \
  --machine "$MACHINE" --models "$WORK/models.json" --worlds "$WORLDS" --parallel "$PARALLEL" \
  >"$WORK/result.json" 2>"$WORK/log" &
ENGINE=$!
vx machine exec "$MACHINE" -- touch /go
wait "$ENGINE" || { tail -40 "$WORK/log" >&2; exit 1; }
END=$(date +%s.%N)
grep -vE ' INFO ' "$WORK/log" | tail -20 >&2 || true
sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$WORK/vote.db"
python3 - "$WORK/result.json" "$(python3 demo/vote/models.py exact)" "$START" "$END" "$PARALLEL" <<'P'
import json, os, platform, sys
from fractions import Fraction
result = json.load(open(sys.argv[1]))
exact, seconds = Fraction(sys.argv[2]), float(sys.argv[4]) - float(sys.argv[3])
ended = sum(result["worlds"].get(state, 0) for state in ("passed", "failed"))
low, high = Fraction(result["failed"]), Fraction(result["failed"]) + Fraction(result["unknown"])
print(json.dumps({
    "worlds_with_a_verdict": ended, "seconds": round(seconds, 1),
    "worlds_a_minute": round(60 * ended / seconds, 1), "parallel": int(sys.argv[5]),
    "states": result["worlds"], "failure_rate_at_least": float(low),
    "failure_rate_at_most": float(high), "exact_failure_rate": float(exact),
    "range_holds_the_exact_rate": low <= exact <= high,
    "host": {"cpus": os.cpu_count(), "kernel": platform.release(), "github_runner": "GITHUB_ACTIONS" in os.environ}}, indent=2))
sys.exit(0 if low <= exact <= high else 1)
P
