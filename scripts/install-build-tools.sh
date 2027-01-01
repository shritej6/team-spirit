#!/usr/bin/env bash
# Installs on Ubuntu what building the monitor and the driver takes, except
# Rust, and prints the directory of Zig 0.17.1 to add to PATH.
# usage: install-build-tools.sh DIRECTORY_FOR_ZIG
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
INTO=$1
NAME=zig-$(uname -m)-linux-0.17.1
case "$(uname -m)" in
x86_64) SUM=3581863e3cbcfd0fce0efc682ce7e9e93da96668a977791d356a26d2a7e9b17a ;;
*) echo "no pinned checksum of Zig for $(uname -m)" >&2; exit 1 ;;
esac
sudo apt-get update -qq >&2
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y -qq build-essential flex bison bc libssl-dev libelf-dev \
  clang protobuf-compiler pkg-config erofs-utils "linux-headers-$(uname -r)" >/dev/null
mkdir -p "$INTO"
curl -fsSL --retry 3 -o "$INTO/$NAME.tar.xz" "https://ziglang.org/download/0.17.1/$NAME.tar.xz"
echo "$SUM  $INTO/$NAME.tar.xz" | sha256sum -c - >&2
tar -xJf "$INTO/$NAME.tar.xz" -C "$INTO"
echo "$INTO/$NAME"
