#!/usr/bin/env bash
# The upgrade to quantum-safe encryption, saved while it is held before one of
# its steps, and copied from there (demo/instant/instant.py).
# usage: test-instant.sh DIRECTORY explore NAME WORDS
#        test-instant.sh DIRECTORY plain NAME HOW AT_ONCE FUTURE...
#        test-instant.sh DIRECTORY reporter own|none|slow
#        test-instant.sh DIRECTORY rival NAME HOW...
# explore: one machine and all its futures, for NAME.worlds and NAME.seconds.
# MODULE is the path of qpu.ko. CPUS (1), PARALLEL (4), PLACES and COPIES (1)
# and LIMIT (1200 seconds) change it. plain: futures "STEP" or "STEP,STEP" as plain processes, without
# Virtax, for NAME.plain. DIRECTORY/root is made by test-nginx-start.sh.
# reporter: the host's crash reporter, for plain: its own, none, or a slow one.
# rival: CRIU is asked to save nginx at each step, for NAME.rival.
# Needs the shield in shield/build and its older parts in shield/build-before.
# CRIU is a program of Linux that saves running processes, without a virtual machine.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/images.sh
mkdir -p "${1:?directory}"; OUT=$(cd "$1" && pwd); WHAT=${2:?explore, plain, reporter or rival}; NAME=${3:?name}; shift 3

files() { # FOLDER: what a machine gets in /opt
  mkdir "$1/shield" "$1/upgrade" "$1/instant"
  cp shield/*.py "$1/shield/"
  for build in build build-before; do
    mkdir "$1/shield/$build"
    cp "shield/$build/"{agent.so,inject,oqsprovider.so} "$1/shield/$build/"
  done
  cp demo/upgrade/*.py demo/upgrade/*.sh demo/qpu.py "$1/upgrade/"
  cp demo/instant/*.py "$1/instant/"
}

disk() { # the id of a boot disk with nginx, both shields and this program
  local files; files=$(mktemp -d)
  files "$files"
  scripts/cached-disk.sh instant "$UBUNTU" "$files" 'sh /opt/upgrade/setup.sh'
  rm -rf "$files"
}

vx() { # start-machine.sh gives every machine one processor. This gives it CPUS
  local words=("$@") i
  for i in "${!words[@]}"; do [ "${words[i]}" != --cpus ] || words[i + 1]=$CPUS; done
  command vx "${words[@]}"
}

# Keeps the disk's id and the steps in DIRECTORY, so that the next call need not make them.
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
  timeout "${LIMIT:-1200}" scripts/explore.sh "$machine" "$OUT" "$NAME" --models "$OUT/$NAME.models" --parallel "${PARALLEL:-4}" \
    --depth 60 --worlds 5000 --world-seconds 90 || {
    sudo pkill -f "engine explore --ledger $OUT/$NAME.db" || true # the time was up: this engine, and no other
    wait; tail -n 40 "$OUT/$NAME.log" >&2; cat "$OUT/$NAME.guest" >&2; exit 1; }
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

reporter() { # own|none|slow: what Linux does with the memory of a process that crashed
  local file=/proc/sys/kernel/core_pattern
  [ -s "$OUT/core_pattern" ] || cat "$file" >"$OUT/core_pattern"
  case $1 in
  own) sudo tee "$file" <<<"$(cat "$OUT/core_pattern")" ;;
  none) echo core | sudo tee "$file" ;;
  slow)
    printf '#!/bin/sh\nsleep 2\ncat >/dev/null\n' >"$OUT/slow-reporter"; chmod 755 "$OUT/slow-reporter"
    sudo install -m 755 "$OUT/slow-reporter" /usr/local/bin/slow-reporter
    echo '|/usr/local/bin/slow-reporter' | sudo tee "$file" ;;
  *) echo "there is no reporter $1: say own, none or slow" >&2; exit 2 ;;
  esac
}

rival() { # how...: in a container, because nginx has to be the one of Ubuntu 24.04
  local files box how; files=$(mktemp -d)
  files "$files"
  box=$(docker run -d --privileged --init -v "$files:/files:ro" "$UBUNTU" sleep 3600)
  docker exec "$box" sh -ec 'cp -r /files/. /opt; sh /opt/upgrade/setup.sh
    apt-get install -y -qq git make gcc pkg-config libprotobuf-dev libprotobuf-c-dev protobuf-c-compiler \
      protobuf-compiler python3-protobuf libcap-dev libnl-3-dev libnet1-dev uuid-dev libaio-dev libbsd-dev iproute2 iptables
    git init -q /criu && git -C /criu fetch -q --depth 1 https://github.com/checkpoint-restore/criu 3c7d4fa013297b431da48eff821db7f2e8b90c27 # v4.2
    git -C /criu checkout -q FETCH_HEAD
    make -s -C /criu -j4 criu && ln -s /criu/criu/criu /usr/local/bin/criu' >"$OUT/$NAME.made" 2>&1 ||
    { tail -40 "$OUT/$NAME.made" >&2; exit 1; }
  docker exec "$box" sh -c 'criu --version; criu check 2>&1' | tee "$OUT/$NAME.criu" || true
  : >"$OUT/$NAME.rival"
  for how in "$@"; do
    docker exec "$box" python3 -B /opt/instant/rival.py "$how" "/tmp/$how" >>"$OUT/$NAME.rival" || echo "the try with $how ended early" >&2
    docker exec "$box" sh -c 'pkill -9 nginx; sleep 1; rm -rf /run/nginx.pid /var/lib/qshield/*' || true
  done
  docker rm -f "$box" >/dev/null
  rm -rf "$files"
  jq -sc 'group_by([.how, .try, .worked])[] | {how: .[0].how, try: .[0].try, worked: .[0].worked, tries: length, says: (map(.says[0]) | unique)}' "$OUT/$NAME.rival"
}

case $WHAT in
explore | plain | rival) "$WHAT" "$@" ;;
reporter) reporter "$NAME" ;;
*) echo "no $WHAT here" >&2; exit 2 ;;
esac
