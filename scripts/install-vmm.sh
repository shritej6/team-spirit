#!/usr/bin/env bash
# Swaps the machine monitor of the Virtax worker on this host, as root. A monitor is
# the program that runs one virtual machine. The first swap keeps Virtax's own as
# virtax-vmm.stock, and --restore puts it back.
# usage: install-vmm.sh PATH_TO_VMM | install-vmm.sh --restore
# Machines started before the swap keep the monitor they run in. Those started
# after it have /dev/qpu0, once the driver is loaded.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
INSTALLED=/usr/local/bin/virtax-vmm
KEPT=$INSTALLED.stock
FOLDER=/run/virtax-quantum
[ "$(id -u)" = 0 ] || { echo "run it as root" >&2; exit 1; }
case "$1" in
--restore)
  [ -f "$KEPT" ] || { echo "there is no $KEPT to restore" >&2; exit 1; }
  FROM=$KEPT
  rm -f /etc/tmpfiles.d/virtax-quantum.conf
  if [ -d "$FOLDER" ]; then rm -f "$FOLDER/engine.sock"; rmdir "$FOLDER"; fi
  ;;
*)
  FROM=$1
  [ -x "$FROM" ] || { echo "$FROM is not a program" >&2; exit 1; }
  [ -f "$KEPT" ] || cp -p "$INSTALLED" "$KEPT"
  # The folder tells the monitor that this host serves quantum devices. It is
  # made again at each boot, since /run is not kept.
  echo "d $FOLDER 0755 root root -" >/etc/tmpfiles.d/virtax-quantum.conf
  systemd-tmpfiles --create /etc/tmpfiles.d/virtax-quantum.conf
  ;;
esac
# Renamed into place: a running program's file cannot be written over.
install -m 0755 "$FROM" "$INSTALLED.new"
mv -f "$INSTALLED.new" "$INSTALLED"
# The worker keeps monitors started ahead of need, which would run the next
# machines in the program before this one. Stopped, it gives them none, and
# its machines run on. A monitor is ended only when its files were all read
# and none is a KVM machine: when in doubt it stays.
systemctl stop virtax-worker
for pid in $(pgrep -x virtax-vmm || true); do
  if held=$(find "/proc/$pid/fd" -ignore_readdir_race -lname 'anon_inode:kvm-vm') && [ -z "$held" ]; then
    kill "$pid" || echo "monitor $pid ended by itself" >&2
  fi
done
systemctl start virtax-worker
systemctl is-active virtax-worker
