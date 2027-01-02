#!/usr/bin/env bash
# For a GitHub runner, the computer that GitHub lends to one job. Do not use it elsewhere.
# Installs Virtax with our monitor, or with all programs of build-change.sh, and gives the
# later steps its address and key. usage: ci-cluster.sh PATH_TO_VMM|FOLDER_OF_PROGRAMS
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
scripts/install-single-node.sh
if [ -d "$1" ]; then
  sudo scripts/install-programs.sh "$1"
else
  chmod +x "$1"
  sudo scripts/install-vmm.sh "$1"
fi
KEY=$(cat ~/virtax-one/.virtax-state/api-key)
# GitHub now hides the key in every log. This comes before any other use of it.
echo "::add-mask::$KEY"
VIRTAX_API=$(cat ~/virtax-one/address)
{ echo "VIRTAX_API_KEY=$KEY"; echo "VIRTAX_API=$VIRTAX_API"; } >>"$GITHUB_ENV"
[ ! -d "$1" ] || VIRTAX_API_KEY=$KEY VIRTAX_API=$VIRTAX_API scripts/wait-programs.sh "$1"
