#!/usr/bin/env bash
# Prints the id of a boot disk with nginx, the shield, its older parts and the
# upgrade mission. A disk made before from the same files is used again.
# Needs the shield in shield/build and its older parts in shield/build-before.
# usage: upgrade-disk.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/shield" "$FILES/upgrade"
cp shield/*.py "$FILES/shield/"
for build in build build-before; do
  mkdir "$FILES/shield/$build"
  cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$FILES/shield/$build/"
done
cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$FILES/upgrade/"
NAME=upgrade-$(cd "$FILES" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-12)
DISK=$(vx disk list --json | jq -r --arg name "$NAME" '[.disks[] | select(.name == $name)][0].id // empty')
if [ -z "$DISK" ]; then
  # It has its name only once all is installed: one that failed is not used.
  DISK=$(scripts/make-disk.sh upgrade-unfinished docker.io/library/ubuntu:24.04 "$FILES" 'sh /opt/upgrade/setup.sh')
  vx disk update "$DISK" --name "$NAME" >/dev/null
fi
echo "$DISK"
