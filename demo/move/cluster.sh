#!/usr/bin/env bash
# For a GitHub runner, the computer that GitHub lends to one job. Do not use it elsewhere.
# Makes two virtual servers on it and a Virtax cluster of both, so that a machine can be
# moved between servers on one free computer. The runner has the control node and the disk
# that both servers share. Our monitor and driver folder are put on both.
# usage: cluster.sh PATH_TO_VMM
# Leaves the address and the key for the later steps, as scripts/ci-cluster.sh does.
# QEMU servers inside one runner are also how github.com/Osiyomeoh/power-cut (MIT) tests.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
VMM=$(realpath "$1"); cd "$(dirname "$0")/../.."
ROOT=$PWD; VERSION=0.1.29; DIR=$HOME/virtax-move
. scripts/host.sh
NET=192.168.77; HERE=$NET.1; NQN=nqn.2026-12.team-spirit
IMAGE=https://cloud-images.ubuntu.com/resolute/current
mkdir -p "$DIR" ~/.ssh; cd "$DIR"

packages() {
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq qemu-system-x86 qemu-utils cloud-image-utils jq openssh-server >/dev/null
  sudo modprobe nvmet-tcp 2>/dev/null || {
    sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "linux-modules-extra-$(uname -r)" >/dev/null
    sudo modprobe nvmet-tcp; }
  sudo chmod 666 /dev/kvm
}

network() { # a bridge for the two servers, with a way out
  local card number; card=$(ip -4 route show default | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -1)
  sudo ip link add ts-move type bridge
  sudo ip addr add "$HERE/24" dev ts-move
  sudo ip link set ts-move up
  for number in 0 1; do
    sudo ip tuntap add dev "ts-move$number" mode tap user "$USER"
    sudo ip link set "ts-move$number" master ts-move up
  done
  sudo sysctl -qw net.ipv4.ip_forward=1
  sudo iptables -t nat -A POSTROUTING -s "$NET.0/24" -o "$card" -j MASQUERADE
  sudo iptables -I FORWARD -i ts-move -j ACCEPT
  sudo iptables -I FORWARD -o ts-move -j ACCEPT
}

set_to() { sudo tee "$1" >/dev/null <<<"$2"; }
pool() { # the shared disk, served over the bridge by Linux itself (NVMe over TCP)
  local base=/sys/kernel/config/nvmet
  local space=$base/subsystems/$NQN:pool/namespaces/1 port=$base/ports/1
  sudo truncate -s 200G /mnt/pool.img
  sudo mkdir -p "$space" "$port"
  set_to "$base/subsystems/$NQN:pool/attr_allow_any_host" 1
  set_to "$space/device_path" /mnt/pool.img
  set_to "$space/device_nguid" 7465616d-2d73-7069-7269-742d6d6f7665
  set_to "$space/enable" 1
  set_to "$port/addr_trtype" tcp; set_to "$port/addr_adrfam" ipv4
  set_to "$port/addr_traddr" "$HERE"; set_to "$port/addr_trsvcid" 4420
  sudo ln -s "$base/subsystems/$NQN:pool" "$port/subsystems/"
}

keys() {
  [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
  cat ~/.ssh/id_ed25519.pub >>~/.ssh/authorized_keys
  printf 'Host %s.*\n  StrictHostKeyChecking accept-new\n  ConnectTimeout 5\n' "$NET" >>~/.ssh/config
  chmod 600 ~/.ssh/authorized_keys ~/.ssh/config
  sudo systemctl start ssh
  ssh -o BatchMode=yes "$USER@$HERE" sudo -n true
}

server() { # number: one virtual server with 2 processors
  local name=server-$1 card=52:54:00:77:00:2$1
  qemu-img create -q -f qcow2 -F qcow2 -b "$DIR/base.img" "$name.qcow2" 30G
  printf '#cloud-config\nhostname: %s\nssh_authorized_keys:\n  - %s\n' "$name" "$(cat ~/.ssh/id_ed25519.pub)" >"$name.user"
  cat >"$name.net" <<N
version: 2
ethernets:
  eth0:
    match: { macaddress: "$card" }
    set-name: eth0
    addresses: [$NET.2$1/24]
    routes: [{ to: default, via: $HERE }]
    nameservers: { addresses: [1.1.1.1, 8.8.8.8] }
N
  cloud-localds --network-config="$name.net" "$name.seed" "$name.user"
  qemu-system-x86_64 -name "$name" -machine q35,accel=kvm -cpu host -smp 2 -m 6G -display none -daemonize \
    -drive "file=$name.qcow2,if=virtio,cache=unsafe" -drive "file=$name.seed,if=virtio,format=raw" \
    -netdev "tap,id=n,ifname=ts-move$1,script=no,downscript=no" -device "virtio-net-pci,netdev=n,mac=$card" \
    -serial "file:$DIR/$name.serial"
}

there() { ssh -n -o BatchMode=yes "ubuntu@$NET.2$1" "${@:2}"; }
up() { # number: waits until the server runs, and can run machines itself
  local try
  for ((try = 0; try < 90; try++)); do ! there "$1" true 2>/dev/null || break; sleep 2; done
  there "$1" 'cloud-init status --wait >/dev/null; test -e /dev/kvm && uname -r' || { tail -30 "server-$1.serial" >&2; exit 1; }
}

toml() {
  local number
  cat <<T
[release]
url = "$BASE"
version = "$VERSION"
[cluster]
name_servers = ["1.1.1.1", "8.8.8.8"]
[cluster.worker]
outside = "eth0"
[cluster.worker.storage.target]
paths = ["$HERE:4420"]
subsystem = "$NQN:pool"
[cluster.worker.storage.pools.shared]
nguid = "7465616d-2d73-7069-7269-742d6d6f7665"
[[control]]
name = "ctl-0"
ssh = "$USER@$HERE"
at = "$HERE"
T
  for number in 0 1; do cat <<T
[[worker]]
name = "worker-$number"
ssh = "ubuntu@$NET.2$number"
at = "$NET.2$number"
[worker.storage.target]
host_nqn = "$NQN:worker-$number"
host_id = "7465616d-2d73-7069-7269-74000000001$number"
T
  done
}

monitor() { # number: our monitor in place of Virtax's own
  scp -q -o BatchMode=yes "$VMM" "$ROOT/scripts/install-vmm.sh" "ubuntu@$NET.2$1:"
  there "$1" 'chmod +x virtax-vmm && sudo bash install-vmm.sh ./virtax-vmm'
}

packages; network; pool; keys
curl -fsSL --retry 3 -o base.img "$IMAGE/resolute-server-cloudimg-amd64.img"
curl -fsSL --retry 3 "$IMAGE/SHA256SUMS" | awk '$2 == "*resolute-server-cloudimg-amd64.img" {print $1 "  base.img"}' | sha256sum -c -
server 0; server 1; up 0; up 1
fetch_installer "$VERSION" "$ROOT/infra/virtax.sha256"
toml >cluster.toml
./virtax-install up cluster.toml
monitor 0; monitor 1
KEY=$(cat .virtax-state/api-key)
echo "::add-mask::$KEY"
{ echo "VIRTAX_API_KEY=$KEY"; echo "VIRTAX_API=$HERE"; } >>"$GITHUB_ENV"
for _ in $(seq 60); do
  # The two workers, and not the control node: each must be there and healthy.
  ! VIRTAX_API_KEY=$KEY VIRTAX_API=$HERE vx node list --json |
    jq -e '[.. | objects | select((.name? // "" | startswith("worker-")) and .health? == "alive")] | length == 2' >/dev/null || exit 0
  sleep 2
done
echo "the two servers are not both alive" >&2; exit 1
