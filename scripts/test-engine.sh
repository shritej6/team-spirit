#!/usr/bin/env bash
# Runs the engine's tests, each in a process of its own, JOBS at a time (4).
# Needs only Python 3.12 or later. SEED=n repeats the random kills of a run.
# usage: test-engine.sh [PART OF], for example 2 3: the second of three parts.
set -euo pipefail
PART=${1:-1} OF=${2:-1}
[[ $PART =~ ^[1-9]$ && $OF =~ ^[1-9]$ && $PART -le $OF ]] || { echo "usage: test-engine.sh [PART OF]" >&2; exit 2; }
cd "$(dirname "$0")/.."
LOGS=$(mktemp -d)
trap 'rm -rf "$LOGS"' EXIT
# Lists every test by its name, and takes each OF-th one from number PART on.
python3 - "$PART" "$OF" >"$LOGS/names" <<'P'
import sys
import unittest
def names(suite):
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            yield from names(test)
        else:
            yield test.id()
part, of = map(int, sys.argv[1:])
found = list(names(unittest.defaultTestLoader.discover("engine/tests", top_level_dir=".")))
print("\n".join(found[part - 1::of]))
P
[ -s "$LOGS/names" ] || { echo "FAIL: no tests found" >&2; exit 1; }
# shellcheck disable=SC2016 # expanded by the inner shell
if xargs -P "${JOBS:-4}" -I{} sh -c 'python3 -m unittest "$1" >"$2/$1" 2>&1 && echo "ok   $1" || { echo "FAIL $1"; cat "$2/$1"; exit 1; }' _ {} "$LOGS" <"$LOGS/names"; then
  echo "PASS: $(wc -l <"$LOGS/names" | tr -d ' ') engine tests, part $PART of $OF"
else
  echo "FAIL: see above" >&2
  exit 1
fi
