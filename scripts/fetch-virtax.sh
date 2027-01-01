#!/usr/bin/env bash
# Puts the source of Virtax v0.1.29 in a new directory.
# usage: fetch-virtax.sh DIRECTORY
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
git clone -q --depth 1 --branch v0.1.29 https://github.com/boxd-sh/virtax "$1"
[ "$(git -C "$1" rev-parse HEAD)" = 9b72aa87b587c453deee2bed14985a1e7dbb6124 ] || { echo "the tag v0.1.29 has moved" >&2; exit 1; }
