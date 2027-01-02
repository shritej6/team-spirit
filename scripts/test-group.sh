#!/usr/bin/env bash
# Copies three machines that send each other numbered messages, many times, and
# counts what each copy of the group lost, doubled, reordered or made impossible.
# Needs a cluster on x86-64 with our monitor. The held, apart, failing and killed runs
# must be clean, and the planted fault must be found.
# usage: test-group.sh PATH_TO_QPU_KO DIRECTORY RUN...
# A RUN is one of these, and can have a number after it, such as held-2:
#   held     as the engine does it
#   apart    the same, with the three saves half a second apart
#   failing  every fifth save and every seventh start of a machine fails
#   killed   the engine is killed at random moments and started again
#   unheld   a planted fault: as apart, by an engine that goes on answering the
#            machines between the saves. The count must see it
#   network  the machines also have a network: no copy of them can start
# DIRECTORY gets the files that demo/group/summary.py tells of, for each RUN.
# CUTS: how often each history is saved. PARALLEL: groups at one time.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=${1:?driver}; OUT=${2:?directory}; shift 2
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
# The seed is printed, so that the same kills can be tried again with SEED.
RANDOM=${SEED:=$$}; echo "seed $SEED"
FILES=$(mktemp -d); trap 'rm -rf "$FILES"' EXIT
mkdir "$FILES/group"
cp demo/group/group.py demo/qpu.py "$FILES/group/"
INSTALLED=$(scripts/cached-disk.sh group "$PYTHON_SLIM" "$FILES" true)
export BOOT_DISK MEMORY=256M
echo '{"cut": {"one_of": ["1/4", "1/4", "1/4", "1/4"]}}' >"$OUT/models.json"

start() { # run -> MACHINES
  local role
  MACHINES=()
  for role in left right "coin:${CUTS:-3}"; do
    BOOT_DISK=$(vx disk copy "$INSTALLED" --name "group-$1-${role%:*}" --json | jq -r .id)
    vx disk wait "$BOOT_DISK" >/dev/null
    MACHINES+=("$(scripts/start-machine.sh "group-$1-${role%:*}" "$MODULE" demo/group/program.sh "$role")")
  done
}

engine() { # run, module, words before it: trouble for demo/group/vx.py, or a time after which it is killed
  local run=$1 module=$2; shift 2
  # shellcheck disable=SC2024 # the results are to be this user's files
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY env "GROUP_CALLS=$OUT/$run.calls" "$@" python3 -m "$module" explore \
    --ledger "$OUT/$run.db" "${MACHINES[@]/#/--machine=}" --models "$OUT/models.json" --vx "$PWD/demo/group/vx.py" \
    --parallel "${PARALLEL:-3}" --world-seconds 40 >"$OUT/$run.json" 2>>"$OUT/$run.log"
}

go() { local machine; for machine in "${MACHINES[@]}"; do vx machine exec "$machine" -- touch /go; done; }

kill_often() { # run: kills the engine until it has finished, 40 times at most
  local killed=0
  while [ "$killed" -lt 40 ] && ! engine "$1" engine timeout --foreground -s KILL "$((RANDOM % 6 + 1)).$((RANDOM % 10))"; do
    killed=$((killed + 1))
  done
  echo "$1: the engine was killed $killed times"
  [ "$killed" -ge 3 ] || { echo "FAIL: too few kills to show anything" >&2; exit 1; }
  engine "$1" engine
}

finish() { # run, clean|faulty
  python3 -m engine export --ledger "$OUT/$1.db" >"$OUT/$1.worlds"
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$OUT/$1.db"
  sudo chown -R "$(id -u)" "$OUT"
  python3 demo/group/summary.py "$OUT" "$1" "$2" ${LINK:+"$LINK"} | tee "$OUT/$1.totals" ||
    { tail -40 "$OUT/$1.log" >&2; echo "FAIL: $1 is not $2" >&2; exit 1; }
}

plug_network() { # gives each machine a net, as machines that talk over TCP need
  local machine net
  net=$(vx network create --name group --json | jq -r .id)
  for machine in "${MACHINES[@]}"; do vx machine plug "$machine" net eth0 "$net" >/dev/null; done
}

without_copies() { # run: the machines themselves end well, every copy is refused
  python3 -m engine export --ledger "$OUT/$1.db" >"$OUT/$1.worlds"
  cat "$OUT/$1.json"; jq -c '[.world, .state, .note[:200]]' "$OUT/$1.worlds"
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$OUT/$1.db"
  sudo chown -R "$(id -u)" "$OUT"
  jq -e '.failed == "0" and .worlds.passed == 1 and .unknown != "0"' "$OUT/$1.json" >/dev/null ||
    { tail -40 "$OUT/$1.log" >&2; echo "FAIL: $1: copies of machines with a network were expected not to start" >&2; exit 1; }
}

for RUN; do
  KIND=${RUN%-*}
  if [ "$KIND" = network ]; then CUTS=1 start "$RUN"; plug_network; else start "$RUN"; fi
  go
  case "$KIND" in
    held) engine "$RUN" engine ;;
    apart) engine "$RUN" engine GROUP_APART=0.5 ;;
    failing) engine "$RUN" engine "GROUP_FAIL=capture 5,create 7" ;;
    killed) kill_often "$RUN" ;;
    unheld) engine "$RUN" engine.tests.unfrozen GROUP_APART=0.5 ;;
    network) engine "$RUN" engine; without_copies "$RUN"; continue ;;
    *) echo "no such run: $RUN" >&2; exit 2 ;;
  esac || { tail -40 "$OUT/$RUN.log" >&2; exit 1; }
  if [ "$KIND" = unheld ]; then finish "$RUN" faulty; else finish "$RUN" clean; fi
done
echo "PASS: $*"
