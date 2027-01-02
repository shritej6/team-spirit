# Source this file: what a Linux host needs before Virtax is installed on it.
# For install-single-node.sh, install-two-servers.sh and rejoin-server.sh.
# shellcheck shell=bash
BASE=https://storage.googleapis.com/virtax-releases

# Stops when there is no KVM or when sudo wants a password. Then installs packages.
check_host() {
  [ -e /dev/kvm ] || { echo "no /dev/kvm on this host" >&2; return 1; }
  sudo -n true
  sudo apt-get update -qq
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq dkms jq openssh-server "linux-headers-$(uname -r)" >/dev/null
}

# Docker leaves the FORWARD policy at DROP, which would cut the machines off.
# Only traffic through the outside card is let by, so Docker's own networks stay apart.
let_docker_forward() { # card
  sudo iptables -L DOCKER-USER >/dev/null 2>&1 || return 0
  sudo iptables -I DOCKER-USER -s 10.64.0.0/10 -o "$1" -j ACCEPT
  sudo iptables -I DOCKER-USER -d 10.64.0.0/10 -i "$1" -m conntrack --ctstate RELATED,ESTABLISHED -j ACCEPT
}

download() { # release, program name in it, target file, file of checksums
  curl -fsSL --retry 3 -o "$3" "$BASE/releases/$1/$2"
  local want; want=$(awk -v f="$1/$2" '$2==f{print $1}' "$4")
  [ -n "$want" ] || { echo "no pinned checksum for $1/$2 in $4" >&2; return 1; }
  echo "$want  $3" | sha256sum -c -
}

fetch_installer() { # release, file of checksums: into this folder, and vx for all
  download "$1" "virtax-install-linux-$(uname -m)" virtax-install "$2"
  download "$1" "vx-linux-$(uname -m).tar.gz" vx.tar.gz "$2"
  chmod +x virtax-install; tar -xzf vx.tar.gz
  sudo install -m 0755 "$(find . -name vx -type f | head -1)" /usr/local/bin/vx
}

# For two servers: the private link between them, and how this one reaches the other.
# shellcheck disable=SC2034 # for the scripts that source this
CONTROL=192.168.77.1 PEER=192.168.77.2
link_up() { # address on the link, that host's key, that host, its address on the link
  # An older link of that name goes first, so a second call works too.
  sudo ip link del ts-link 2>/dev/null || true
  sudo ip link add ts-link type wireguard
  sudo wg set ts-link listen-port 51820 private-key /etc/ts-link/key \
    peer "$2" endpoint "$3:51820" allowed-ips "$4/32" persistent-keepalive 15
  sudo ip addr add "$1/24" dev ts-link
  sudo ip link set ts-link up
}
# shellcheck disable=SC2034 # for the scripts that source this
find_route() { # address: sets CARD, our outside card, and FIRST, our address on it
  local route; route=$(ip -4 route get "$1")
  CARD=$(sed -n 's/.* dev \([^ ]*\).*/\1/p' <<<"$route" | head -1)
  FIRST=$(sed -n 's/.* src \([^ ]*\).*/\1/p' <<<"$route" | head -1)
}
