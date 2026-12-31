#!/usr/bin/env bash
# Makes a boot disk that holds Python, NVIDIA's decoding server from
# build-decoder.sh and one prepared recording, and prints its id.
# usage: chip-disk.sh FOLDER, which `python3 -m chip.prepare` wrote
set -euo pipefail
cd "$(dirname "$0")/.."
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir -p "$FILES/chip/build"
cp chip/*.py "$FILES/chip/"
cp -r chip/build/bin chip/build/lib "$FILES/chip/build/"
cp -r "${1:?folder}" "$FILES/recording"
# The last command fails here, not in every world, when the server cannot run.
scripts/make-disk.sh chip docker.io/library/python:3.13-slim "$FILES" '
  cd /opt; echo "{\"outcome\": 0}" | python3 -m chip.world /opt/recording'
