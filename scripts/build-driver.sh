#!/usr/bin/env bash
# Builds driver/qpu.ko on Linux for Virtax's guest kernel. The driver gives the
# programs in a machine the file /dev/qpu0, our simulated quantum device.
# Leaves qpu.ko in OUTPUT_DIRECTORY and prints the kernel version that it fits.
# usage: build-driver.sh KERNEL_TREE OUTPUT_DIRECTORY
# KERNEL_TREE is linux-6.18.66 with Virtax's configuration, after
# "make modules_prepare". The guest checks neither signatures nor symbol
# versions, so a full kernel build is not needed.
set -euo pipefail
KERNEL=$(cd "${1:?usage: build-driver.sh KERNEL_TREE OUTPUT_DIRECTORY}" && pwd)
mkdir -p "${2:?usage: build-driver.sh KERNEL_TREE OUTPUT_DIRECTORY}"
OUT=$(cd "$2" && pwd)
SOURCE=$(cd "$(dirname "$0")/../driver" && pwd)
[ "$(cat "$KERNEL/include/config/kernel.release")" = 6.18.66 ] || { echo "KERNEL_TREE is not 6.18.66" >&2; exit 1; }
cp "$SOURCE"/Kbuild "$SOURCE"/*.c "$OUT"/
make -C "$KERNEL" M="$OUT" KBUILD_MODPOST_WARN=1 modules
modinfo -F vermagic "$OUT/qpu.ko"
