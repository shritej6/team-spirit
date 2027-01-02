#!/usr/bin/env bash
# As make-disk.sh, but the disk has a name with a hash of its image, files and command.
# Prints the id of the disk. Copy it before use: other runs share it.
# A disk made before from the same files and command is
# used again. usage: cached-disk.sh NAME IMAGE FOLDER COMMAND
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
NAME=${1:?name}; IMAGE=${2:?image}; FOLDER=${3:?folder}; COMMAND=${4:?command}
SUMS=$(cd "$FOLDER" && find . -type f -print0 | sort -z | xargs -0 sha256sum)
CACHED=$NAME-$(printf '%s\n' "$IMAGE" "$COMMAND" "$SUMS" | sha256sum | cut -c1-12)
DISK=$(vx disk list --json | jq -r --arg name "$CACHED" '[.disks[] | select(.name == $name)][0].id // empty')
if [ -z "$DISK" ]; then
  # It has its name only once all is installed: one that failed is not used.
  # It stays for other runs, so it does not belong to the one that asks for it.
  DISK=$(MADE_BY="" scripts/make-disk.sh "$NAME-unfinished" "$IMAGE" "$FOLDER" "$COMMAND")
  vx disk update "$DISK" --name "$CACHED" >/dev/null
fi
echo "$DISK"
