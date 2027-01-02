#!/usr/bin/env bash
# Readies the source of Virtax's guest kernel for building modules. Downloads it from
# kernel.org, checks its sum, and prints its folder for build-driver.sh.
# usage: prepare-kernel.sh VIRTAX_CHECKOUT DIRECTORY
set -euo pipefail
CONFIGS=$(cd "${1:?usage: prepare-kernel.sh VIRTAX_CHECKOUT DIRECTORY}" && pwd)/guest/linux/configs/6.18.66
INTO=${2:?usage: prepare-kernel.sh VIRTAX_CHECKOUT DIRECTORY}
SUM=ec20b4abccab56c0656ae93aa869d650b3436edb6a88cf557b66fb44911811a9
case "$(uname -m)" in x86_64) CONFIG=x86-64.config ;; aarch64) CONFIG=arm64.config ;; *) echo "unknown machine" >&2; exit 1 ;; esac
mkdir -p "$INTO"
curl -fsSL --retry 3 -o "$INTO/linux.tar.xz" https://cdn.kernel.org/pub/linux/kernel/v6.x/linux-6.18.66.tar.xz
echo "$SUM  $INTO/linux.tar.xz" | sha256sum -c - >&2
tar -xJf "$INTO/linux.tar.xz" -C "$INTO"
cp "$CONFIGS/$CONFIG" "$INTO/linux-6.18.66/.config"
make -s -C "$INTO/linux-6.18.66" olddefconfig >&2
make -s -C "$INTO/linux-6.18.66" -j "$(nproc)" modules_prepare >&2
echo "$INTO/linux-6.18.66"
