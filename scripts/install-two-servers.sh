#!/usr/bin/env bash
# Installs a pinned Virtax cluster on this x86-64 Linux host and a second one,
# with our monitor on both. This host also serves the disk that both share.
# usage: install-two-servers.sh SECOND_ADDRESS PATH_TO_SPDK PATH_TO_VMM
# Needs SSH with a key, and sudo without a password, to both hosts.
set -euo pipefail
SECOND=${1:?usage: install-two-servers.sh SECOND_ADDRESS PATH_TO_SPDK PATH_TO_VMM}
SPDK=$(realpath "${2:?path to SPDK}"); VMM=$(realpath "${3:?path to the monitor}")
VERSION=0.1.29; DIR=${CLUSTER_DIR:-$HOME/virtax-two}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/host.sh"
ROUTE=$(ip -4 route get "$SECOND")
CARD=$(sed -n 's/.* dev \([^ ]*\).*/\1/p' <<<"$ROUTE" | head -1)
FIRST=$(sed -n 's/.* src \([^ ]*\).*/\1/p' <<<"$ROUTE" | head -1)
# Virtax gives each server 64 GiB of the disk at a time. The file takes up only
# what is written to it.
POOL_SIZE=${POOL_SIZE:-256G}
NAME=nqn.2026-12.team-spirit:worker; CONTROL=192.168.77.1; PEER=192.168.77.2

worker() { # number, address
  cat <<T
[[worker]]
name = "worker-$1"
ssh = "$USER@$2"
at = "$2"
[worker.storage.target]
host_nqn = "$NAME-$1"
host_id = "7465616d-2d73-7069-7269-74000000000$1"
T
}

# A private link between the two hosts, encrypted, where each knows the other by
# its key. The shared disk is served on it alone. The cluster's own node is on it
# too: that node and a worker both take port 7401 of their address.
link_key() { # makes this host's key if it has none, and prints the public half
  sudo mkdir -p -m 700 /etc/ts-link
  sudo test -s /etc/ts-link/key || wg genkey | sudo install -m 600 /dev/stdin /etc/ts-link/key
  sudo cat /etc/ts-link/key | wg pubkey
}
link_up() { # address on the link, that host's key, that host, its address on the link
  sudo ip link del ts-link 2>/dev/null || true
  sudo ip link add ts-link type wireguard
  sudo wg set ts-link listen-port 51820 private-key /etc/ts-link/key \
    peer "$2" endpoint "$3:51820" allowed-ips "$4/32" persistent-keepalive 15
  sudo ip addr add "$1/24" dev ts-link
  sudo ip link set ts-link up
}
on_second() { ssh -o BatchMode=yes "$USER@$SECOND" bash -s; }

for host in "$FIRST" "$SECOND"; do
  { declare -f check_host let_docker_forward; echo "set -e; check_host; sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq wireguard-tools >/dev/null; let_docker_forward $CARD"; } |
    ssh -o BatchMode=yes "$USER@$host" bash -s &
  PIDS+=($!)
done
for pid in "${PIDS[@]}"; do wait "$pid"; done
KEY_FIRST=$(link_key)
KEY_SECOND=$({ declare -f link_key; echo link_key; } | on_second)
link_up "$CONTROL" "$KEY_SECOND" "$SECOND" "$PEER"
{ declare -f link_up; echo "set -e; link_up $PEER $KEY_FIRST $FIRST $CONTROL"; } | on_second
ping -c 1 -W 5 "$PEER" >/dev/null || { echo "the link between the hosts does not work" >&2; exit 1; }
systemctl is-active -q spdk-pool || "$ROOT/scripts/serve-pool.sh" "$SPDK" "$CONTROL" "$POOL_SIZE" "$NAME-0" "$NAME-1"

mkdir -p "$DIR"; cd "$DIR"
fetch_installer "$VERSION" "$ROOT/infra/virtax.sha256"
cat >cluster.toml <<T
[release]
url = "$BASE"
version = "$VERSION"
[cluster]
name_servers = ["1.1.1.1", "8.8.8.8"]
[cluster.worker]
outside = "$CARD"
[cluster.worker.storage]
local = "/var/lib/virtax/storage"
[cluster.worker.storage.target]
paths = ["$CONTROL:4420"]
subsystem = "nqn.2026-12.team-spirit:pool"
[cluster.worker.storage.pools.shared]
nguid = "7465616d-2d73-7069-7269-742d706f6f6c"
[[control]]
name = "ctl-0"
ssh = "$USER@$FIRST"
at = "$CONTROL"
$(worker 0 "$FIRST")
$(worker 1 "$SECOND")
T
./virtax-install up cluster.toml
echo "$CONTROL" >address
for host in "$FIRST" "$SECOND"; do
  # A folder that only this user can change: what is in it runs as root.
  THERE=$(ssh -n -o BatchMode=yes "$USER@$host" mktemp -d)
  scp -q -o BatchMode=yes "$VMM" "$USER@$host:$THERE/virtax-vmm"
  scp -q -o BatchMode=yes "$ROOT/scripts/install-vmm.sh" "$USER@$host:$THERE/"
  ssh -n -o BatchMode=yes "$USER@$host" "chmod +x '$THERE/virtax-vmm'; sudo bash '$THERE/install-vmm.sh' '$THERE/virtax-vmm'; rm -r '$THERE'"
done
