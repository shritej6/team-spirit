#!/usr/bin/env bash
# Puts the programs of build-change.sh in place of Virtax's own on this server, as root.
# Every node of a cluster must get the same folder. Only a server without machines is
# changed: a machine keeps the monitor that it was started with, and that would be a mix.
# The first swap keeps Virtax's own program beside ours, as NAME.stock.
# usage: install-programs.sh FOLDER
# After it the cluster agrees on the rules of our programs, and the stock ones cannot go back.
set -euo pipefail
[ $# = 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
[ "$(id -u)" = 0 ] || { echo "run it as root" >&2; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
FOLDER=$(cd "$1" && pwd)
BIN=/usr/local/bin

serves() { [ "$(systemctl show -p LoadState --value "$1")" = loaded ]; }
each_service() { # what to do, services that this server may have...
  local action=$1 unit; shift
  for unit; do ! serves "$unit" || systemctl "$action" "$unit"; done
}
# A monitor with a KVM machine is a running machine. Those without one wait for work.
machines() {
  local pid
  for pid in $(pgrep -x virtax-vmm || true); do
    [ -z "$(find "/proc/$pid/fd" -ignore_readdir_race -lname 'anon_inode:kvm-vm')" ] || echo "$pid"
  done
}
swap() { # program: renamed into place, as a running program's file cannot be written over
  [ -f "$BIN/$1" ] || return 0
  [ -f "$BIN/$1.stock" ] || cp -p "$BIN/$1" "$BIN/$1.stock"
  install -m 0755 "$FOLDER/$1" "$BIN/$1.new"
  mv -f "$BIN/$1.new" "$BIN/$1"
}
here() { # the programs that must run on this server, with commas
  local list=""
  ! serves virtax-control || list+=virtax-control,
  ! serves virtax-worker || list+=virtax-worker,
  ! serves virtax-ingress || list+=virtax-ingress,
  echo "$list"
}

python3 "$HERE/running-programs.py" "$FOLDER" --folder-only
FOUND=$(machines)
[ -z "$FOUND" ] || { echo "refused: this server runs machines already" >&2; exit 1; }
chmod +x "$FOLDER"/virtax-* "$FOLDER/vx"

each_service stop virtax-worker virtax-ingress virtax-storage virtax-control
for program in virtax-control virtax-worker virtax-ingress vx; do swap "$program"; done
# On a server that is a whole cluster, the ingress program also made the network.
each_service reload virtax-single-node
each_service start virtax-control virtax-storage
# The monitor's own script also ends the idle stock monitors, and starts the worker.
! serves virtax-worker || bash "$HERE/install-vmm.sh" "$FOLDER/virtax-vmm"
each_service start virtax-ingress
python3 "$HERE/running-programs.py" "$FOLDER" --must "$(here)"
