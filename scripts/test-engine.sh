#!/usr/bin/env bash
# Runs the engine's tests, each in a process of its own, JOBS at a time (4).
# Needs only Python 3.12 or later. SEED=n repeats the random kills of a run.
set -euo pipefail
cd "$(dirname "$0")/.."
LOGS=$(mktemp -d)
trap 'rm -rf "$LOGS"' EXIT
python3 - >"$LOGS/names" <<'P'
import unittest
def names(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from names(test)
        else:
            yield test.id()
print("\n".join(names(unittest.defaultTestLoader.discover("engine/tests", top_level_dir="."))))
P
[ -s "$LOGS/names" ] || { echo "FAIL: no tests found" >&2; exit 1; }
# shellcheck disable=SC2016 # expanded by the inner shell
if xargs -P "${JOBS:-4}" -I{} sh -c 'python3 -m unittest "$1" >"$2/$1" 2>&1 && echo "ok   $1" || { echo "FAIL $1"; cat "$2/$1"; exit 1; }' _ {} "$LOGS" <"$LOGS/names"; then
  echo "PASS: $(wc -l <"$LOGS/names" | tr -d ' ') engine tests"
else
  echo "FAIL: see above" >&2
  exit 1
fi
