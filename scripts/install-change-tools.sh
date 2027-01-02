#!/usr/bin/env bash
# Installs on Ubuntu what building all of Virtax's programs takes, and prints the folder to
# put in front of PATH. Versions and checksums come from Virtax's own file `setup`, so the
# tools are the ones its authors build with. Rust itself must be there already.
# usage: install-change-tools.sh VIRTAX_CHECKOUT FOLDER_FOR_THE_TOOLS
# A tool that is in the folder already, from a cache, is not fetched again.
set -euo pipefail
[ $# = 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
[ "$(uname -m)" = x86_64 ] || { echo "only for x86_64" >&2; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
CHECKOUT=$(cd "$1" && pwd)
mkdir -p "$2/bin"; INTO=$(cd "$2" && pwd)

# The first value of a name in `setup`. x86_64 is the first processor there.
pinned() {
  local value; value=$(sed -n "/^ *$1=/{s///p;q;}" "$CHECKOUT/setup")
  [ -n "$value" ] || { echo "Virtax's setup does not name $1" >&2; return 1; }
  echo "$value"
}
fetch() { # address, file, checksum
  curl -fsSL --retry 3 -o "$2" "$1"
  echo "$3  $2" | sha256sum --check --quiet >&2
}

install_go() {
  local version sum; version=$(pinned go_version); sum=$(pinned go_sha256)
  [ "$("$INTO/go/bin/go" env GOVERSION 2>/dev/null)" != "go$version" ] || return 0
  fetch "https://go.dev/dl/go$version.linux-amd64.tar.gz" "$INTO/go.tar.gz" "$sum"
  rm -rf "$INTO/go"
  tar -xzf "$INTO/go.tar.gz" -C "$INTO"
  rm "$INTO/go.tar.gz"
}
install_linker() {
  local version sum; version=$(pinned bpf_linker_version); sum=$(pinned bpf_linker_sha256)
  [ "$("$INTO/bin/bpf-linker" --version 2>/dev/null)" != "bpf-linker $version" ] || return 0
  fetch "https://github.com/aya-rs/bpf-linker/releases/download/v$version/bpf-linker-x86_64-unknown-linux-musl.tar.zst" \
    "$INTO/linker.tar.zst" "$sum"
  tar --zstd -xf "$INTO/linker.tar.zst" -C "$INTO/bin"
  rm "$INTO/linker.tar.zst"
}
# The network programs in the kernel need the nightly Rust that their folder names.
install_rust() {
  local file channel
  for file in rust-toolchain.toml worker/ebpf/rust-toolchain.toml; do
    channel=$(sed -n 's/^channel *= *"\(.*\)"/\1/p' "$CHECKOUT/$file")
    rustup toolchain install "$channel" --profile minimal --component rust-src,clippy,rustfmt >&2
  done
}

# One of Virtax's own tests asks this server for certificates.
install_pebble() {
  local version sum; version=$(pinned pebble_version); sum=$(pinned pebble_sha256)
  ! "$INTO/bin/pebble" -version 2>/dev/null | grep -qF "$version" || return 0
  fetch "https://github.com/letsencrypt/pebble/releases/download/v$version/pebble-linux-amd64.tar.gz" "$INTO/pebble.tar.gz" "$sum"
  tar -xzf "$INTO/pebble.tar.gz" -C "$INTO"
  install -m 755 "$INTO/pebble-linux-amd64/linux/amd64/pebble" "$INTO/bin/pebble"
  rm "$INTO/pebble.tar.gz"
}

ZIG=$("$HERE/install-build-tools.sh" "$INTO" | tail -1)
ln -sf "$ZIG/zig" "$INTO/bin/zig"
install_go
ln -sf "$INTO/go/bin/go" "$INTO/bin/go"
install_linker
install_pebble
install_rust
# Virtax builds its Go part with downloads turned off, so the modules are fetched here.
# go.sum in the checkout holds their checksums.
(cd "$CHECKOUT/worker/images" && GOTOOLCHAIN=local "$INTO/bin/go" mod download) >&2
echo "$INTO/bin"
