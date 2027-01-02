#!/usr/bin/env bash
# Puts one build in place on this computer and on each server of its cluster, and then asks
# the cluster if all nodes run it. For the two virtual servers of demo/change/servers.sh, where
# the control node and the entrance are on this computer. Do it before the first machine.
# usage: install-programs-servers.sh FOLDER USER@SERVER...
# Needs VIRTAX_API and VIRTAX_API_KEY, and sudo without a password here and there.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
FOLDER=$(cd "$1" && pwd); shift
cd "$(dirname "$0")/.."

there() { # server: its copy of the folder and of the scripts is kept, for later checks
  ssh -n -o BatchMode=yes "$1" 'rm -rf change && mkdir -p change/programs'
  scp -q -o BatchMode=yes scripts/{install-programs.sh,install-vmm.sh,running-programs.py} "$1:change/"
  scp -q -o BatchMode=yes "$FOLDER"/* "$1:change/programs/"
  ssh -n -o BatchMode=yes "$1" 'sudo bash change/install-programs.sh change/programs'
}

sudo scripts/install-programs.sh "$FOLDER"
for server; do echo "== $server"; there "$server"; done
scripts/wait-programs.sh "$FOLDER"
