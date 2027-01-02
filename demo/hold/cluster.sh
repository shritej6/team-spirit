#!/usr/bin/env bash
# For a GitHub runner, the computer that GitHub lends to one job. Do not use it elsewhere.
# Installs stock Virtax with a client that is really outside: the client lives in a network
# namespace of its own, and the card between the two is the card that Virtax serves.
# A client on the host itself would go around the ingress programs.
# usage: cluster.sh [PATH_TO_VMM]. With a path, that monitor takes the place of Virtax's own.
# Leaves the address and the key for the later steps, as scripts/ci-cluster.sh does.
set -euo pipefail
VMM=${1:-}; [ -z "$VMM" ] || VMM=$(realpath "$VMM")
cd "$(dirname "$0")/../.."
ROOT=$PWD; VERSION=0.1.29; DIR=$HOME/virtax-one
. scripts/host.sh
CARD=ts-out ADDR=192.168.78.1 CLIENT=192.168.78.2

outside() { # the card of Virtax, and the client's namespace at its other end
  sudo ip netns add ts-client
  sudo ip link add "$CARD" type veth peer name eth0 netns ts-client
  sudo ip addr add "$ADDR/24" dev "$CARD"
  sudo ip link set "$CARD" up
  sudo ip netns exec ts-client sh -ec "ip addr add $CLIENT/24 dev eth0; ip link set lo up
    ip link set eth0 up; ip route add default via $ADDR"
  # A real card brings packets with their checksums done and not joined together.
  sudo ip netns exec ts-client ethtool -K eth0 tx off gso off tso off gro off >/dev/null
  sudo ethtool -K "$CARD" gro off >/dev/null
}

ssh_to_self() { # the installer reaches each server over SSH
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
  cat ~/.ssh/id_ed25519.pub >>~/.ssh/authorized_keys
  chmod 600 ~/.ssh/authorized_keys
  sudo systemctl start ssh
  ssh-keyscan -T 5 "$ADDR" >>~/.ssh/known_hosts 2>/dev/null
  ssh -o BatchMode=yes "$USER@$ADDR" true
}

check_host
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq ethtool tcpdump >/dev/null
outside; ssh_to_self; let_docker_forward "$CARD"
mkdir -p "$DIR"; cd "$DIR"
fetch_installer "$VERSION" "$ROOT/infra/virtax.sha256"
./virtax-install init --example single-node
sed -i -e "s/ubuntu@192\.0\.2\.10/$USER@$ADDR/; s/192\.0\.2\.10/$ADDR/g" -e "s/^outside = .*/outside = \"$CARD\"/" \
  -e "s/^version = .*/version = \"$VERSION\"/" -e "s/^size = .*/size = \"${POOL_SIZE:-24GiB}\"/" cluster.toml
# Our own programs follow newer rules. By itself a cluster takes them an hour after the swap.
[ -z "${RAISE_AFTER:-}" ] || sed -i -e "0,/^\[cluster\]$/s//[cluster]\nraise_after = $RAISE_AFTER/" cluster.toml
./virtax-install up cluster.toml
[ -z "$VMM" ] || { chmod +x "$VMM"; sudo "$ROOT/scripts/install-vmm.sh" "$VMM"; }
KEY=$(cat .virtax-state/api-key)
echo "::add-mask::$KEY"
{ echo "VIRTAX_API_KEY=$KEY"; echo "VIRTAX_API=$ADDR"; } >>"$GITHUB_ENV"
