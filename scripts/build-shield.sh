#!/usr/bin/env bash
# Builds the shield into shield/build: the agent, the injector, the OpenSSL
# provider with X25519MLKEM768, and the test client. --faults also builds the
# damaged parts that the tests must see refused.
# Needs Ubuntu 24.04 x86-64 with gcc, cmake, ninja, libssl-dev; go for tests.
set -euo pipefail
cd "$(dirname "$0")/../shield"
LIBOQS=5a1a854b0dc9f2141bdc771c555ee60c37950183      # 0.16.0
PROVIDER=7e9d095aff7967fab9a8ce693e3da5357dc59d58    # 0.12.0
OUT=$PWD/build
CC_FLAGS=(-O2 -Wall -Wextra -Werror)
AGENT_FLAGS=("${CC_FLAGS[@]}" -shared -fPIC -fvisibility=hidden)

fetch() { # NAME COMMIT: a commit id cannot be moved, unlike a tag
  [ ! -d "$OUT/src/$1" ] || return 0
  git init -q "$OUT/src/$1"
  git -C "$OUT/src/$1" fetch -q --depth 1 "https://github.com/open-quantum-safe/$1" "$2"
  git -C "$OUT/src/$1" checkout -q FETCH_HEAD
}

provider() {
  [ ! -e "$OUT/oqsprovider.so" ] || return 0
  fetch liboqs "$LIBOQS"; fetch oqs-provider "$PROVIDER"
  cmake -S "$OUT/src/liboqs" -B "$OUT/liboqs" -GNinja -DOQS_MINIMAL_BUILD=KEM_ml_kem_768 \
    -DOQS_BUILD_ONLY_LIB=ON -DOQS_DIST_BUILD=ON -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
    -DCMAKE_INSTALL_PREFIX="$OUT/oqs"
  ninja -C "$OUT/liboqs" install
  cmake -S "$OUT/src/oqs-provider" -B "$OUT/provider" -GNinja -DCMAKE_BUILD_TYPE=Release \
    -Dliboqs_DIR="$OUT/oqs/lib/cmake/liboqs"
  ninja -C "$OUT/provider" oqsprovider
  cp "$OUT/provider/lib/oqsprovider.so" "$OUT/oqsprovider.so"
}

agent() { # OUTPUT [EXTRA FLAGS]
  gcc "${AGENT_FLAGS[@]}" "${@:2}" -o "$1" agent/agent.c -lssl -lcrypto
}

faults() {
  local f
  for f in version layout provider agent; do
    mkdir -p "$OUT/faults/$f"
    cp "$OUT/inject" "$OUT/agent.so" "$OUT/oqsprovider.so" "$OUT/faults/$f/"
  done
  agent "$OUT/faults/version/agent.so" '-DSHIELD_OPENSSL="9.9."'
  agent "$OUT/faults/layout/agent.so" -DSHIELD_X25519=0x9999
  head -c 5000 "$OUT/oqsprovider.so" >"$OUT/faults/provider/oqsprovider.so"
  head -c 5000 "$OUT/agent.so" >"$OUT/faults/agent/agent.so"
}

mkdir -p "$OUT"
provider >"$OUT/provider.log" 2>&1 || { tail -20 "$OUT/provider.log" >&2; exit 1; }
agent "$OUT/agent.so"
gcc "${CC_FLAGS[@]}" -o "$OUT/inject" agent/inject.c
if [ "${1:-}" = "--faults" ]; then
  faults
  (cd tests && go vet ./... && go build -o "$OUT/load" .)
fi
echo "built in shield/build"
