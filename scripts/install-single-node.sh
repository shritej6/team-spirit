#!/usr/bin/env bash
# Installs a pinned one-server Virtax cluster on the Linux host this runs on.
# For a fresh x86-64 server: a GitHub runner or a boxd machine (region fra).
# Needs /dev/kvm, Ubuntu's apt and sudo without a password. Changes the host: packages,
# firewall rules, an SSH key for itself and the Virtax services.
# RAISE_AFTER and DEAD_AFTER, in seconds, go into the cluster's file when they are set.
# Leaves the address in CLUSTER_DIR/address and the key in .virtax-state/api-key there.
set -euo pipefail
VERSION="${VIRTAX_VERSION:-0.1.29}"
POOL_SIZE="${POOL_SIZE:-24GiB}"
DIR="${CLUSTER_DIR:-$HOME/virtax-one}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
. "$ROOT/scripts/host.sh"

# The installer of Virtax reaches every server over SSH, also the one that it runs on.
allow_ssh_to_self() {
  mkdir -p ~/.ssh && chmod 700 ~/.ssh
  [ -f ~/.ssh/id_ed25519 ] || ssh-keygen -q -t ed25519 -N '' -f ~/.ssh/id_ed25519
  grep -qxFf ~/.ssh/id_ed25519.pub ~/.ssh/authorized_keys 2>/dev/null || cat ~/.ssh/id_ed25519.pub >> ~/.ssh/authorized_keys
  chmod 600 ~/.ssh/authorized_keys
  # boxd turns the SSH service of its machines off. There one of our own listens to this
  # host alone, and takes only keys. Started by systemd, since each login there has its own
  # view of the mounts, in which a network that is made later is missing.
  if [ "$1" = 127.0.0.1 ]; then
    sudo ssh-keygen -A >/dev/null
    systemctl is-active -q sshd-self || sudo systemd-run -q --unit=sshd-self -p RuntimeDirectory=sshd /usr/sbin/sshd -D \
      -o ListenAddress=127.0.0.1 -o PasswordAuthentication=no -o KbdInteractiveAuthentication=no
    sleep 1
  else sudo systemctl start ssh; fi
  ssh-keyscan -T 5 "$1" >> ~/.ssh/known_hosts 2>/dev/null
  ssh -o BatchMode=yes "$USER@$1" true
}

# The way to a public address shows the outside card, and our address on it.
ROUTE=$(ip -4 route get 1.1.1.1)
CARD=$(sed -n 's/.* dev \([^ ]*\).*/\1/p' <<<"$ROUTE" | head -1)
ADDR=$(sed -n 's/.* src \([^ ]*\).*/\1/p' <<<"$ROUTE" | head -1)
echo "kernel $(uname -r), card $CARD, release $VERSION"
SELF=$ADDR
[ "$(systemctl is-enabled ssh.socket 2>/dev/null)" != masked ] || SELF=127.0.0.1
check_host; allow_ssh_to_self "$SELF"; let_docker_forward "$CARD"
mkdir -p "$DIR"; cd "$DIR"
fetch_installer "$VERSION" "$ROOT/infra/virtax.sha256"
[ -f cluster.toml ] || ./virtax-install init --example single-node
# The example names an address of the documentation range. Put in this host's own.
sed -i -e "s/ubuntu@192\.0\.2\.10/$USER@$SELF/; s/192\.0\.2\.10/$ADDR/g" -e "s/^outside = .*/outside = \"$CARD\"/" \
  -e "s/^version = .*/version = \"$VERSION\"/" -e "s/^size = .*/size = \"$POOL_SIZE\"/" cluster.toml
for option in RAISE_AFTER DEAD_AFTER; do
  [ -z "${!option:-}" ] || sed -i -e "/^${option,,} = /d" -e "0,/^\[cluster\]$/s//[cluster]\n${option,,} = ${!option}/" cluster.toml
done
./virtax-install up cluster.toml
echo "$ADDR" > address
