#!/usr/bin/env bash
# Tests the live upgrade on a private nginx. Needs root, nginx and Linux x86-64.
# Any argument goes to Python's unittest, for example one test name.
# Builds the shield first, with the damaged parts that it must refuse. Needs no Virtax.
set -euo pipefail
cd "$(dirname "$0")/.."
[ "$(id -u)" = 0 ] || { echo "run as root: attaching to nginx needs it" >&2; exit 1; }
scripts/build-shield.sh --faults
cd shield/tests
[ $# -gt 0 ] || set -- test_processes test_control test_library test_live test_rehearsal test_killed test_customers test_repeat test_copies test_unchanged
SAID=$(mktemp); trap 'rm -f "$SAID"' EXIT
python3 -W ignore::ResourceWarning -m unittest -v "$@" 2>&1 | tee "$SAID"
# Some are skipped on other systems. Here that would hide a test that did not run.
! grep -q "^OK (.*skipped=" "$SAID" || { echo "FAIL: a test was skipped" >&2; exit 1; }
