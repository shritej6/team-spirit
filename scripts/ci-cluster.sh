#!/usr/bin/env bash
# For a GitHub runner, the computer that GitHub lends to one job. Do not use it elsewhere.
# Installs Virtax with our monitor, and gives the later
# steps its address and key. usage: ci-cluster.sh PATH_TO_VMM
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
scripts/install-single-node.sh
chmod +x "$1"
sudo scripts/install-vmm.sh "$1"
KEY=$(cat ~/virtax-one/.virtax-state/api-key)
# GitHub now hides the key in every log. This comes before any other use of it.
echo "::add-mask::$KEY"
{ echo "VIRTAX_API_KEY=$KEY"; echo "VIRTAX_API=$(cat ~/virtax-one/address)"; } >>"$GITHUB_ENV"
