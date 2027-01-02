#!/usr/bin/env bash
# Needs a cluster. run-program.sh calls it for the demo `pay`.
# Prints the id of a boot disk with Python and the payment mission. A disk made
# before from the same files is used again. usage: pay-disk.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/images.sh
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/pay"
cp demo/pay/*.py demo/qpu.py "$FILES/pay/"
scripts/cached-disk.sh pay "$PYTHON_SLIM" "$FILES" 'python3 -B -c "import sqlite3, socket"'
