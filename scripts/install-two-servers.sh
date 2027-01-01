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
NAME=nqn.2026-12.team-spirit:worker; CONTROL=192.168.77.1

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

# The cluster's own node and a worker both take port 7401 of their address. So
# that node gets one of its own, on a private link between the two hosts.
link() { # this address, that address, address on the link
  sudo ip link del ts-link 2>/dev/null || true
  sudo ip link add ts-link type vxlan id 9 dstport 4790 local "$1" remote "$2"
  sudo ip addr add "$3/24" dev ts-link
  sudo ip link set ts-link up
}

link "$FIRST" "$SECOND" "$CONTROL"
{ declare -f link; echo "set -e; link $SECOND $FIRST ${CONTROL%.*}.2"; } | ssh -o BatchMode=yes "$USER@$SECOND" bash -s
ping -c 1 -W 3 "${CONTROL%.*}.2" >/dev/null || { echo "the link between the hosts does not work" >&2; exit 1; }
for host in "$FIRST" "$SECOND"; do
  { declare -f check_host let_docker_forward; echo "set -e; check_host; let_docker_forward $CARD"; } |
    ssh -o BatchMode=yes "$USER@$host" bash -s &
  PIDS+=($!)
done
for pid in "${PIDS[@]}"; do wait "$pid"; done
systemctl is-active -q spdk-pool || "$ROOT/scripts/serve-pool.sh" "$SPDK" "$FIRST" "$POOL_SIZE" "$NAME-0" "$NAME-1"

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
paths = ["$FIRST:4420"]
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
  scp -q -o BatchMode=yes "$VMM" "$ROOT/scripts/install-vmm.sh" "$USER@$host:/tmp/"
  ssh -o BatchMode=yes "$USER@$host" "chmod +x '/tmp/$(basename "$VMM")' && sudo bash /tmp/install-vmm.sh '/tmp/$(basename "$VMM")'"
done
