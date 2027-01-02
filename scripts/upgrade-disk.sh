#!/usr/bin/env bash
# Prints the id of a boot disk with nginx, the shield, its older parts and the
# upgrade missions (demo/upgrade, demo/same). A disk made before from the same files is
# used again, so copy it before use. Needs a cluster.
# Needs the shield in shield/build and its older parts in shield/build-before.
# usage: upgrade-disk.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/images.sh
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/shield" "$FILES/upgrade" "$FILES/same"
cp shield/*.py "$FILES/shield/"
for build in build build-before; do
  mkdir "$FILES/shield/$build"
  cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$FILES/shield/$build/"
done
cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$FILES/upgrade/"
cp demo/same/*.py "$FILES/same/"
scripts/cached-disk.sh upgrade "$UBUNTU" "$FILES" 'sh /opt/upgrade/setup.sh'
