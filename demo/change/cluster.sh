#!/usr/bin/env bash
# For a GitHub runner, the computer that GitHub lends to one job. Do not use it elsewhere.
# Raises the cluster of the trials with a client that is really outside, and puts the programs
# of scripts/build-change.sh in it.
# usage: cluster.sh one|two FOLDER_OF_PROGRAMS
#   one   one server, by demo/hold/cluster.sh
#   two   two virtual servers that can die, by demo/change/servers.sh
set -euo pipefail
[ $# = 2 ] && [ -d "$2" ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
PROGRAMS=$(cd "$2" && pwd)
cd "$(dirname "$0")/../.."

use() { # folder of the installer, address: for the commands below
  VIRTAX_API_KEY=$(cat "$1/.virtax-state/api-key") VIRTAX_API=$2
  export VIRTAX_API_KEY VIRTAX_API
}
# servers.sh has these in its cluster file. Without raise_after = 0 the cluster goes on for a
# while by the rules of the stock programs, which know no change of several machines.
at_once() {
  local file
  for file in control worker ingress; do
    sudo sed -i -e '/^raise_after = /d' -e '/^dead_after = /d' -e 's/^\[common\]$/&\nraise_after = 0\ndead_after = 10/' "/etc/virtax/$file.toml"
  done
}

case $1 in
one)
  demo/hold/cluster.sh
  use ~/virtax-one 192.168.78.1; at_once
  sudo scripts/install-programs.sh "$PROGRAMS"
  scripts/wait-programs.sh "$PROGRAMS" ;;
two)
  demo/change/servers.sh up
  use ~/virtax-change 192.168.77.1
  scripts/install-programs-servers.sh "$PROGRAMS" ubuntu@192.168.77.20 ubuntu@192.168.77.21 ;;
*) echo "no $1 here" >&2; exit 2 ;;
esac
