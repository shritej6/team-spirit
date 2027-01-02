#!/usr/bin/env bash
# Serves a file of this host as one disk over the network (NVMe over TCP), for a
# Virtax cluster of more than one server. SPDK does it in an ordinary program:
# boxd's kernel has no part for it. It keeps one processor busy all the time.
# usage: serve-pool.sh PATH_TO_SPDK ADDRESS SIZE HOST_NAME...
# HOST_NAME is the NVMe name of a host that may use the disk. A name proves
# nothing and the traffic is not encrypted, so ADDRESS has to be on a link that
# sees to both: only an address of a WireGuard link is taken.
# It runs as the service spdk-pool until `systemctl stop spdk-pool`. The file stays.
set -euo pipefail
[ $# -ge 4 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
SPDK=$(cd "$1" && pwd)
ADDRESS=${2:?address}; SIZE=${3:?size}; shift 3
SUBSYSTEM=nqn.2026-12.team-spirit:pool
NGUID=7465616d2d7370697269742d706f6f6c
FILE=/var/lib/team-spirit/pool.img
rpc() { sudo python3 "$SPDK/scripts/rpc.py" "$@"; }

CARD=$(ip -4 -o addr show | awk -v a="$ADDRESS" '{split($4, x, "/")} x[1] == a {print $2}')
[ -n "$CARD" ] && [ -n "$(ip -o link show dev "$CARD" type wireguard)" ] ||
  { echo "refused: $ADDRESS is not on a WireGuard link of this host" >&2; exit 1; }
# Linux takes what is sent to an address of its own from any card. Here only the
# link and this host itself may send to it.
GUARD=(INPUT -d "$ADDRESS" ! -i "$CARD" -m addrtype ! --src-type LOCAL -j DROP)
sudo iptables -C "${GUARD[@]}" 2>/dev/null || sudo iptables -I "${GUARD[@]}"
# It holds the machines' disks and memory: root's alone, before anything is in it.
sudo install -d -m 700 "$(dirname "$FILE")"
sudo test -e "$FILE" || sudo install -m 600 /dev/null "$FILE"
sudo chmod 600 "$FILE"
# A pool that is served already, and on this address alone, is a success.
if systemctl is-active -q spdk-pool; then
  [ "$(rpc nvmf_subsystem_get_listeners "$SUBSYSTEM" | jq -c '[.[].address | .traddr + ":" + .trsvcid]')" = "[\"$ADDRESS:4420\"]" ] ||
    { echo "refused: a pool is served already, and not on $ADDRESS alone; stop spdk-pool first" >&2; exit 1; }
  echo "$SUBSYSTEM is served already at $ADDRESS:4420"; exit 0
fi
sudo truncate -s "$SIZE" "$FILE"
sudo systemd-run --quiet --unit spdk-pool --property LimitMEMLOCK=infinity \
  "$SPDK/build/bin/nvmf_tgt" --no-huge -s 2048 -m 0x1 --wait-for-rpc
for _ in $(seq 50); do sudo test -S /var/tmp/spdk.sock && break; sleep 0.2; done
rpc -t 30 framework_start_init
rpc framework_wait_init
rpc nvmf_create_transport -t TCP >/dev/null
rpc bdev_aio_create --fallocate "$FILE" pool 4096 >/dev/null
rpc nvmf_create_subsystem "$SUBSYSTEM" -s TEAMSPIRIT0001
rpc nvmf_subsystem_add_ns "$SUBSYSTEM" pool -g "$NGUID" >/dev/null
for host in "$@"; do rpc nvmf_subsystem_add_host "$SUBSYSTEM" "$host"; done
rpc nvmf_subsystem_add_listener "$SUBSYSTEM" -t tcp -a "$ADDRESS" -s 4420
echo "$SUBSYSTEM at $ADDRESS:4420"
