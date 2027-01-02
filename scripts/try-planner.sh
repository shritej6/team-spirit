#!/usr/bin/env bash
# Asks real Claude for upgrade plans, 6 questions in all. Works on a Mac.
# Asks for the API key at a hidden prompt and never saves it. Arguments go to
# try-planner.py. The library goes into a temporary folder that is removed at the end.
set -euo pipefail
cd "$(dirname "$0")/.."
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT
new_enough() { "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
PYTHON=""
for name in python3 python3.14 python3.13 python3.12 python3.11 python3.10 /opt/homebrew/bin/python3 /usr/local/bin/python3; do
  if command -v "$name" >/dev/null && new_enough "$name"; then PYTHON="$name"; break; fi
done
[ -n "$PYTHON" ] || { echo "Python 3.10 or newer is needed: https://www.python.org/downloads/" >&2; exit 2; }
echo "Preparing (about 20 seconds)"
"$PYTHON" -m venv "$TMP/venv"
"$TMP/venv/bin/pip" install --quiet --disable-pip-version-check anthropic==2.25.0
"$TMP/venv/bin/python" scripts/try-planner.py "$@"
