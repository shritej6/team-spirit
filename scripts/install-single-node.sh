#!/usr/bin/env bash
# Installs a pinned one-server Virtax cluster on the Linux host this runs on.
# For a fresh x86-64 server: a GitHub runner or a boxd machine (region fra).
set -euo pipefail
VERSION="${VIRTAX_VERSION:-0.1.29}"
POOL_SIZE="${POOL_SIZE:-24GiB}"
DIR="${CLUSTER_DIR:-$HOME/virtax-one}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT/scripts/host.sh"

allow_ssh_to_self() {
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
  grep -qxFf ~/.ssh/id_ed25519.pub ~/.ssh/authorized_keys 2>/dev/null || cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys
  chmod 600 ~/.ssh/authorized_keys
  sudo systemctl start ssh
  ssh-keyscan -T 5 "$1" >> ~/.ssh/known_hosts 2>/dev/null
  ssh -o BatchMode=yes "$USER@$1" true
}

ROUTE=$(ip -4 route get 1.1.1.1)
CARD=$(sed -n 's/.* dev \([^ ]*\).*/\1/p' <<<"$ROUTE" | head -1)
ADDR=$(sed -n 's/.* src \([^ ]*\).*/\1/p' <<<"$ROUTE" | head -1)
echo "kernel $(uname -r), card $CARD, release $VERSION"
check_host; allow_ssh_to_self "$ADDR"; let_docker_forward "$CARD"
mkdir -p "$DIR"; cd "$DIR"
fetch_installer "$VERSION" "$ROOT/infra/virtax.sha256"
[ -f cluster.toml ] || ./virtax-install init --example single-node
sed -i -e "s/ubuntu@192\.0\.2\.10/$USER@$ADDR/; s/192\.0\.2\.10/$ADDR/g" -e "s/^outside = .*/outside = \"$CARD\"/" \
  -e "s/^version = .*/version = \"$VERSION\"/" -e "s/^size = .*/size = \"$POOL_SIZE\"/" cluster.toml
./virtax-install up cluster.toml
echo "$ADDR" > address
