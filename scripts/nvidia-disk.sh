#!/usr/bin/env bash
# Makes a boot disk that holds Python, NVIDIA's cudaq-qec 0.9.1 and the two-shot
# program of demo/nvidia, and prints its id. Needs a cluster. The disk is the caller's.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/images.sh
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/nvidia"
cp repro/cudaq-qec-1010/{reproduce.py,requirements.txt} demo/nvidia/two_shots.py "$FILES/nvidia/"
# /tmp is in the machine's memory, and too small to unpack this in. The last
# command fails here, not in a thousand worlds, when the bug does not show.
scripts/make-disk.sh nvidia "$PYTHON_SLIM" "$FILES" '
  TMPDIR=/opt pip install -q --no-cache-dir --root-user-action ignore -r /opt/nvidia/requirements.txt
  python3 /opt/nvidia/reproduce.py --shots 0'
