#!/usr/bin/env bash
# Serves a file of this host as one disk over the network (NVMe over TCP), for a
# Virtax cluster of more than one server. SPDK does it in an ordinary program:
# boxd's kernel has no part for it. It keeps one processor busy all the time.
# usage: serve-pool.sh PATH_TO_SPDK ADDRESS SIZE HOST_NAME...
# HOST_NAME is the NVMe name of a host that may use the disk; no other may. The
# traffic is not encrypted: ADDRESS must be on a private network.
set -euo pipefail
SPDK=$(cd "${1:?usage: serve-pool.sh PATH_TO_SPDK ADDRESS SIZE HOST_NAME...}" && pwd)
ADDRESS=${2:?address}; SIZE=${3:?size}; shift 3
SUBSYSTEM=nqn.2026-12.team-spirit:pool
NGUID=7465616d2d7370697269742d706f6f6c
FILE=/var/lib/team-spirit/pool.img
rpc() { sudo python3 "$SPDK/scripts/rpc.py" "$@"; }

if systemctl is-active -q spdk-pool; then echo "the pool is served already" >&2; exit 1; fi
sudo mkdir -p "$(dirname "$FILE")"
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
