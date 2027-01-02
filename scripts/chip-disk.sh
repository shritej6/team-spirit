#!/usr/bin/env bash
# Makes a boot disk that holds Python, NVIDIA's decoding server from
# build-decoder.sh and one prepared recording, and prints its id. Needs a cluster.
# The disk belongs to the caller.
# usage: chip-disk.sh FOLDER, which `python3 -m chip.prepare` wrote
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/images.sh
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir -p "$FILES/chip/build"
cp chip/*.py "$FILES/chip/"
cp -R chip/build/bin chip/build/lib "$FILES/chip/build/"
cp -R "${1:?folder}" "$FILES/recording"
# The last command fails here, not in every world, when the server cannot run.
scripts/make-disk.sh chip "$PYTHON_SLIM" "$FILES" '
  cd /opt; echo "{\"outcome\": 0}" | python3 -m chip.world /opt/recording'
