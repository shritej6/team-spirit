#!/usr/bin/env bash
# For a GitHub runner, the computer that GitHub lends to one job. Do not use it elsewhere.
# Makes two virtual servers on it and a Virtax cluster of both, made so that either server
# can die: the control node, the disk that both share, the entrance for callers from
# outside (ingress) and the caller itself are on the runner, and so outside both servers.
# The programs are Virtax's own. lose.sh takes a server away and gives it back.
# usage: servers.sh up|start NUMBER|healthy NUMBER [SECONDS]
#   up       makes it all, and leaves the address and the key for the later steps
#   start    switches a server on, from its own disk
#   healthy  waits until the server answers and Virtax calls its worker alive
# Callers run in the network namespace ts-client and call 192.168.78.1, where the public
# ports are: sudo ip netns exec ts-client curl 192.168.78.1:PORT
# QEMU servers inside one runner are also how github.com/Osiyomeoh/power-cut (MIT) tests.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/../.."
ROOT=$PWD; VERSION=0.1.29; DIR=$HOME/virtax-change
. scripts/host.sh
NET=192.168.77; HERE=$NET.1; DOOR=$NET.2; NQN=nqn.2026-12.team-spirit; PUBLIC=192.168.78.1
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

network() { # a bridge for the two servers, with a way out, and a place for the callers
  local card number; card=$(ip -4 route show default | sed -n 's/.* dev \([^ ]*\).*/\1/p' | head -1)
  sudo ip link add ts-move type bridge
  sudo ip addr add "$HERE/24" dev ts-move
  sudo ip addr add "$DOOR/24" dev ts-move # the entrance, beside the control node, needs its own
  sudo ip link set ts-move up
  for number in 0 1; do
    sudo ip tuntap add dev "ts-move$number" mode tap user "$USER"
    sudo ip link set "ts-move$number" master ts-move up
  done
  sudo sysctl -qw net.ipv4.ip_forward=1
  sudo iptables -t nat -A POSTROUTING -s "$NET.0/24" -o "$card" -j MASQUERADE
  sudo iptables -I FORWARD -i ts-move -j ACCEPT
  sudo iptables -I FORWARD -o ts-move -j ACCEPT
  sudo ip netns add ts-client
  sudo ip link add ts-door type veth peer name eth0 netns ts-client
  sudo ip addr add "$PUBLIC/24" dev ts-door
  sudo ip link set ts-door up
  sudo ip -n ts-client addr add 192.168.78.2/24 dev eth0
  sudo ip -n ts-client link set eth0 up
  sudo ip -n ts-client link set lo up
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

card() { echo "52:54:00:77:00:2$1"; }
server() { # number: the disk of one virtual server
  local name=server-$1
  qemu-img create -q -f qcow2 -F qcow2 -b "$DIR/base.img" "$name.qcow2" 30G
  printf '#cloud-config\nhostname: %s\nssh_authorized_keys:\n  - %s\n' "$name" "$(cat ~/.ssh/id_ed25519.pub)" >"$name.user"
  cat >"$name.net" <<N
version: 2
ethernets:
  eth0:
    match: { macaddress: "$(card "$1")" }
    set-name: eth0
    addresses: [$NET.2$1/24]
    routes: [{ to: default, via: $HERE }]
    nameservers: { addresses: [1.1.1.1, 8.8.8.8] }
N
  cloud-localds --network-config="$name.net" "$name.seed" "$name.user"
}

# cache=unsafe: a program that forgets to sync loses data here when the server dies, as on
# a real one. A disk that loses what was synced is not tested, since the runner stays on.
start() { # number: 2 processors, 6 GB
  local name=server-$1
  qemu-system-x86_64 -name "$name" -machine q35,accel=kvm -cpu host -smp 2 -m 6G -display none -daemonize \
    -drive "file=$name.qcow2,if=virtio,cache=unsafe" -drive "file=$name.seed,if=virtio,format=raw" \
    -netdev "tap,id=n,ifname=ts-move$1,script=no,downscript=no" -device "virtio-net-pci,netdev=n,mac=$(card "$1")" \
    -serial "file:$DIR/$name.serial" -pidfile "$DIR/$name.pid"
}

there() { ssh -n -o BatchMode=yes "ubuntu@$NET.2$1" "${@:2}"; }
ready() { # number: waits until a new server runs, and can run machines itself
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
dead_after = 10
raise_after = 0
[[cluster.ranges]]
name = "ports"
use = "ports"
blocks = ["$PUBLIC/32"]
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
[[ingress]]
name = "ingress-0"
ssh = "$USER@$HERE"
at = "$DOOR"
addresses = ["$PUBLIC"]
edge = ["ts-door"]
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

healthy() { # number, seconds at most
  local end=$((SECONDS + ${2:-120}))
  until there "$1" true 2>/dev/null &&
    timeout 5 vx node list --json | jq -e --arg n "worker-$1" '[.. | objects | select(.name? == $n and .health? == "alive")] | length == 1' >/dev/null; do
    [ "$SECONDS" -lt "$end" ] || { echo "server $1 is not healthy after ${2:-120} seconds" >&2; return 1; }
    sleep 0.5
  done
}

up() {
  packages; network; pool; keys
  curl -fsSL --retry 3 -o base.img "$IMAGE/resolute-server-cloudimg-amd64.img"
  curl -fsSL --retry 3 "$IMAGE/SHA256SUMS" | awk '$2 == "*resolute-server-cloudimg-amd64.img" {print $1 "  base.img"}' | sha256sum -c -
  server 0; server 1; start 0; start 1; ready 0; ready 1
  fetch_installer "$VERSION" "$ROOT/infra/virtax.sha256"
  toml >cluster.toml
  ./virtax-install up cluster.toml
  VIRTAX_API_KEY=$(cat .virtax-state/api-key) VIRTAX_API=$HERE
  export VIRTAX_API_KEY VIRTAX_API
  echo "::add-mask::$VIRTAX_API_KEY"
  { echo "VIRTAX_API_KEY=$VIRTAX_API_KEY"; echo "VIRTAX_API=$HERE"; } >>"$GITHUB_ENV"
  healthy 0; healthy 1
}

case $1 in
up | start | healthy) "$@" ;;
*) echo "no $1 here" >&2; exit 2 ;;
esac
