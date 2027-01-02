#!/usr/bin/env bash
# Installs a pinned Virtax cluster on this x86-64 Linux host and a second one,
# with our monitor on both. This host also serves the disk that both share.
# usage: install-two-servers.sh SECOND_ADDRESS PATH_TO_SPDK PATH_TO_VMM
# Needs SSH with a key, and sudo without a password, to both hosts.
# Each of them is a worker, which runs machines. This one also has the control node.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
SECOND=$1
SPDK=$(realpath "${2:?path to SPDK}"); VMM=$(realpath "${3:?path to the monitor}")
VERSION=0.1.29; DIR=${CLUSTER_DIR:-$HOME/virtax-two}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/scripts/host.sh"
find_route "$SECOND"
# Virtax gives each server 64 GiB of the disk at a time. The file takes up only
# what is written to it.
POOL_SIZE=${POOL_SIZE:-256G}
NAME=nqn.2026-12.team-spirit:worker

# One worker for cluster.toml. The host_id is the text team-spirit with the number, in hex.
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

# The private link between the two hosts is encrypted, and each knows the other by
# its key. The shared disk is served on it alone. The cluster's own node is on it
# too: that node and a worker both take port 7401 of their address.
link_key() { # makes this host's key if it has none, and prints the public half
  sudo mkdir -p -m 700 /etc/ts-link
  sudo test -s /etc/ts-link/key || wg genkey | sudo install -m 600 /dev/stdin /etc/ts-link/key
  sudo cat /etc/ts-link/key | wg pubkey
}
# Runs the script that it reads on the other host. `declare -f` sends our functions along.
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
"$ROOT/scripts/serve-pool.sh" "$SPDK" "$CONTROL" "$POOL_SIZE" "$NAME-0" "$NAME-1"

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
