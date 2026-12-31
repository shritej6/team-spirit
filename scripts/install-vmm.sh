#!/usr/bin/env bash
# Swaps the machine monitor of the Virtax worker on this host, as root.
# usage: install-vmm.sh PATH_TO_VMM | install-vmm.sh --restore
# Machines started before the swap keep the monitor they run in. Those started
# after it have /dev/qpu0, once the driver is loaded.
set -euo pipefail
INSTALLED=/usr/local/bin/virtax-vmm
KEPT=$INSTALLED.stock
FOLDER=/run/virtax-quantum
[ "$(id -u)" = 0 ] || { echo "run it as root" >&2; exit 1; }
case "${1:?usage: install-vmm.sh PATH_TO_VMM | --restore}" in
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
# machines in the program before this one. One that has no machine has no KVM
# machine open, and is ended.
for pid in $(pgrep -x virtax-vmm || true); do
  if ! find "/proc/$pid/fd" -lname 'anon_inode:kvm-vm' 2>/dev/null | grep -q .; then kill "$pid" || true; fi
done
systemctl restart virtax-worker
systemctl is-active virtax-worker
