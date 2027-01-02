#!/usr/bin/env bash
# Builds NVIDIA's decoding server 0.9.1 for the CPU into chip/build, from its
# public source. NVIDIA ships it only in a container of several GB. The server finds
# the likely error in the measured results of a quantum chip.
# Needs Linux x86-64, git, curl and 8 GB of disk. No graphics card.
# A finished download has a file .ready, so a second call does not repeat it.
# The log is chip/build/build.log. Remove chip/build to start again.
set -euo pipefail
cd "$(dirname "$0")/../chip"
QEC=83e53fdf06335728a86a39638a7bc6d646c8bacc        # cudaq-qec, tag 0.9.1
CUDAQ=1750574c92c613ff76c52fdbaa9289d864a3d640      # cuda-quantum, named by QEC's .cudaq_version
MAMBA=https://github.com/mamba-org/micromamba-releases/releases/download/2.10.0-0/micromamba-linux-64
MAMBA_SHA=73ffc9f5294c552c6abf3c647a014e3076a19e6dccd01286302e923a1cba9d1d
OUT=$PWD/build
WORK=$OUT/work
export MAMBA_ROOT_PREFIX=$WORK/mamba

tools() { # compilers, CUDA's headers and LLVM, without touching the system
  [ ! -e "$WORK/tools/.ready" ] || return 0
  curl -fsSL "$MAMBA" -o "$WORK/micromamba"
  echo "$MAMBA_SHA  $WORK/micromamba" | sha256sum -c -
  chmod +x "$WORK/micromamba"
  "$WORK/micromamba" create -y -q -p "$WORK/tools" --override-channels -c conda-forge \
    cuda-nvcc=12.9 cuda-{cudart,driver,nvrtc,nvtx}-dev=12.9 cuda-cudart-static=12.9 \
    libnvjitlink-dev=12.9 gxx_linux-64=13 gfortran_linux-64=13 llvmdev=22.1 \
    zlib zstd libxml2-devel libblas cmake=4 ninja python=3.12
  touch "$WORK/tools/.ready"
}

fetch() { # NAME COMMIT [FOLDER...]: a commit id cannot be moved, unlike a tag
  [ ! -e "$WORK/$1/.ready" ] || return 0
  rm -rf "${WORK:?}/$1"; git init -q "$WORK/$1"
  [ $# -eq 2 ] || git -C "$WORK/$1" sparse-checkout set "${@:3}"
  git -C "$WORK/$1" fetch -q --depth 1 --filter=blob:none "https://github.com/NVIDIA/$1" "$2"
  git -C "$WORK/$1" checkout -q FETCH_HEAD
  touch "$WORK/$1/.ready"
}

# The realtime library comes first, because the decoding server links to it.
build() {
  local prefix=$WORK/realtime
  cmake -G Ninja -S "$WORK/cuda-quantum/realtime" -B "$WORK/build-realtime" \
    -DCUDAQ_REALTIME_BUILD_TESTS=OFF -DCMAKE_INSTALL_PREFIX="$prefix"
  cmake --build "$WORK/build-realtime"
  cmake --install "$WORK/build-realtime"
  cp "$WORK"/cuda-quantum/runtime/cudaq/realtime/*.h "$prefix/include/cudaq/realtime/"
  cmake -G Ninja -S "$WORK/cudaq-qec/libs/qec" -B "$WORK/build-qec" \
    -DCUDAQ_QEC_DECODERS_ONLY=ON -DCUDAQ_QEC_BUILD_TRT_DECODER=OFF \
    -DCUDAQ_REALTIME_ROOT="$prefix"
  cmake --build "$WORK/build-qec" --target decoding_server cudaq-qec-pymatching
}

collect() { # what runs, and nothing else
  mkdir -p "$OUT/bin" "$OUT/lib/decoder-plugins"
  cp "$WORK/build-qec/bin/decoding_server" "$OUT/bin/"
  cp "$WORK"/build-qec/lib/libcudaq-qec*.so "$WORK"/realtime/lib/libcudaq-realtime*.so "$OUT/lib/"
  cp "$WORK/build-qec/lib/decoder-plugins/libcudaq-qec-pymatching.so" "$OUT/lib/decoder-plugins/"
  cp -L "$WORK"/tools/lib/{libcudart.so.12,libstdc++.so.6,libgcc_s.so.1} "$OUT/lib/"
  "$WORK"/tools/bin/x86_64-conda-linux-gnu-strip "$OUT/bin/decoding_server" "$OUT"/lib/*.so* "$OUT"/lib/decoder-plugins/*
}

mkdir -p "$WORK"
{
  tools
  fetch cudaq-qec "$QEC"
  fetch cuda-quantum "$CUDAQ" realtime runtime/cudaq/realtime
  # The script of micromamba reads names that are not set, which `set -u` would refuse.
  set +u; eval "$("$WORK/micromamba" shell activate -s bash -p "$WORK/tools")"; set -u
  export CUDAHOSTCXX=$CXX
  build
  collect
} >"$OUT/build.log" 2>&1 || { tail -30 "$OUT/build.log" >&2; exit 1; }
echo "built in chip/build"
