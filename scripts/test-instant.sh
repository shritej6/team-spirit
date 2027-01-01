#!/usr/bin/env bash
# The upgrade to quantum-safe encryption, saved while it is held before one of
# its steps, and copied from there (demo/instant/instant.py).
# usage: test-instant.sh DIRECTORY explore NAME WORDS
#        test-instant.sh DIRECTORY plain NAME HOW AT_ONCE FUTURE...
# explore: one machine and all its futures, for NAME.worlds and NAME.seconds.
# MODULE is the path of qpu.ko. CPUS (1), PARALLEL (4), PLACES and COPIES (1)
# change it. plain: futures "STEP" or "STEP,STEP" as plain processes, without
# Virtax, for NAME.plain. DIRECTORY/root is made by test-nginx-start.sh.
# Needs the shield in shield/build and its older parts in shield/build-before.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p "${1:?directory}"; OUT=$(cd "$1" && pwd); WHAT=${2:?explore or plain}; NAME=${3:?name}; shift 3

disk() { # the id of a boot disk with nginx, both shields and this program
  local files; files=$(mktemp -d); trap 'rm -rf "$files"' RETURN
  mkdir "$files/shield" "$files/upgrade" "$files/instant"
  cp shield/*.py "$files/shield/"
  for build in build build-before; do
    mkdir "$files/shield/$build"
    cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$files/shield/$build/"
  done
  cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$files/upgrade/"
  cp demo/instant/*.py "$files/instant/"
  scripts/cached-disk.sh instant docker.io/library/ubuntu:24.04 "$files" 'sh /opt/upgrade/setup.sh'
}

vx() { # start-machine.sh gives every machine one processor. This gives it CPUS
  local words=("$@") i
  for i in "${!words[@]}"; do [ "${words[i]}" != --cpus ] || words[i + 1]=$CPUS; done
  command vx "${words[@]}"
}

explore() { # the words of demo/instant/program.sh, as one
  local machine how
  . scripts/env.sh
  [ -s "$OUT/disk" ] || disk >"$OUT/disk"
  BOOT_DISK=$(vx disk copy "$(cat "$OUT/disk")" --name "$NAME" --json | jq -r .id)
  vx disk wait "$BOOT_DISK" >/dev/null
  export CPUS=${CPUS:-1}; export -f vx
  machine=$(BOOT_DISK=$BOOT_DISK MEMORY=512M scripts/start-machine.sh "$NAME-$$" "${MODULE:?driver}" demo/instant/program.sh "$1")
  for how in now before cut; do
    [ -s "$OUT/$how.steps" ] || vx machine exec "$machine" -- cat "/opt/upgrade/steps-$how" >"$OUT/$how.steps"
  done
  python3 demo/instant/models.py "${PLACES:-1}" "${COPIES:-1}" >"$OUT/$NAME.models"
  (sleep 12; vx machine exec "$machine" -- cat /log >"$OUT/$NAME.guest" 2>&1 || true) &
  # 60 questions in one history: Virtax holds 64 layers of memory at most.
  scripts/explore.sh "$machine" "$OUT" "$NAME" --models "$OUT/$NAME.models" --parallel "${PARALLEL:-4}" \
    --depth 60 --worlds 5000 --world-seconds 90 || { wait; cat "$OUT/$NAME.guest" >&2; exit 1; }
  jq -c --arg name "$NAME" --arg words "$1" --arg seconds "$(cat "$OUT/$NAME.seconds")" \
    '{name: $name, words: $words, seconds: $seconds} + .worlds' "$OUT/$NAME.json"
}

plain() { # how, at once, future...
  local root=$OUT/root-instant
  if [ ! -e "$root" ]; then # the root of test-nginx-start.sh, with another program
    sudo cp -al "$OUT/root" "$root"
    sudo cp -r demo/instant "$root/opt/"
    sudo rm "$root/opt/nginx-start/timed.py"
    sudo cp demo/instant/plain.py "$root/opt/nginx-start/timed.py"
  fi
  mkdir -p "$OUT/space"
  # shellcheck disable=SC2024 # the results are to be this user's files
  sudo python3 demo/instant/plain.py race "$root" "$OUT/space" "$@" >"$OUT/$NAME.plain"
}

"$WHAT" "$@"
