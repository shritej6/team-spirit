#!/usr/bin/env bash
# Scripts that fail or are stopped on a real Virtax cluster, and with the real
# sudo: nothing that they made may be left, and no engine may run on. What was
# there before must stay. scripts/tests has the same with a stand-in for vx.
# PASS means that the cluster is as before after each of them.
# usage: test-ends.sh PATH_TO_QPU_KO
# Needs the patched monitor (install-vmm.sh) on an x86-64 server.
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
. scripts/images.sh
MODULE=$1
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
at_end() { rm -rf "$WORK"; }
WORK=$(mktemp -d)

there() { # all that this cluster has
  local kind
  for kind in machine point disk network; do vx "$kind" list --json | jq -r --arg kind "$kind" '.[][] | "\($kind) \(.id) \(.name)"'; done | sort
}
until_copies() { # waits until the engine has started a copy
  local i
  for ((i = 0; i < 600; i++)); do
    if vx machine list --json | jq -e '[.machines[] | select(.name // "" | startswith("qf-"))] | length > 0' >/dev/null; then return 0; fi
    sleep 0.1
  done
  echo "the engine never started a copy" >&2; return 1
}
clean() { # what was done, its exit code, the code that is right or "any" but 0
  if [ "$3" = any ]; then [ "$2" != 0 ]; else [ "$2" = "$3" ]; fi || { echo "FAIL: $1 ended with $2" >&2; cat "$WORK/said" >&2; exit 1; }
  there >"$WORK/after"
  diff "$WORK/before" "$WORK/after" >&2 || { echo "FAIL: $1: not as before (< gone, > left)" >&2; cat "$WORK/said" >&2; exit 1; }
  ! pgrep -af '^python3 -m engine' >&2 || { echo "FAIL: $1: an engine runs on" >&2; exit 1; }
  echo "ok: $1: code $2, nothing left"
}
stopped() { # signal, command...: stops it and all it runs once there are copies -> CODE
  local signal=$1 job; shift
  set -m; "$@" >"$WORK/said" 2>&1 & job=$!; set +m
  until_copies; kill "-$signal" -- "-$job"
  CODE=0; wait "$job" || CODE=$?
}

# Plays a disk of somebody else, which must still be there after every case.
vx disk from-image "$BUSYBOX" --architecture x86-64 --name "somebody-$$" "${MINE[@]}" --json >/dev/null
there >"$WORK/before"

head -c 2000 "$MODULE" >"$WORK/damaged.ko"
CODE=0; MADE_BY="" scripts/start-machine.sh "ends-$$" "$WORK/damaged.ko" demo/vote/program.sh >"$WORK/said" 2>&1 || CODE=$?
clean "a machine whose driver is damaged" "$CODE" any
CODE=0; MADE_BY="" scripts/make-disk.sh "ends-$$" "$BUSYBOX" demo/vote false >"$WORK/said" 2>&1 || CODE=$?
clean "a disk whose command fails" "$CODE" any

# At a terminal, which `script` plays: Ctrl-C is a letter that is typed there.
CODE=0; { until_copies; printf '\003'; sleep 20; } | MADE_BY="" script -qefc "scripts/test-split.sh '$MODULE'" /dev/null >"$WORK/said" 2>&1 || CODE=$?
clean "Ctrl-C at a terminal in test-split.sh" "$CODE" 130
stopped INT env MADE_BY= scripts/test-split.sh "$MODULE"; clean "SIGINT to test-split.sh" "$CODE" 130
stopped INT env MADE_BY= scripts/test-kills.sh "$MODULE" 0; clean "SIGINT to test-kills.sh" "$CODE" 130
mkdir "$WORK/app"
stopped TERM env MADE_BY= scripts/run-program.sh "$MODULE" "$WORK/app" vote "" 200 4; clean "SIGTERM to a run of the app" "$CODE" 143

# explore.sh alone keeps its machines, to look at or go on, and says how to remove them.
MACHINE=$(MADE_BY="" scripts/start-machine.sh "ends-$$" "$MODULE" demo/teleport/program.sh right)
mkdir "$WORK/alone"
stopped INT env MADE_BY= scripts/explore.sh "$MACHINE" "$WORK/alone" run
[ "$CODE" = 130 ] || { echo "FAIL: explore.sh ended with $CODE" >&2; cat "$WORK/said" >&2; exit 1; }
sudo python3 -c 'import sys; from pathlib import Path; from engine.ledger import Ledger; print("the ledger says:", Ledger(Path(sys.argv[1])).last_stop())' "$WORK/alone/run.db"
bash -euo pipefail -c "$(sed -n 's/^to remove the machines and points of this run: //p' "$WORK/said")"
clean "explore.sh, and then the command that it prints" "$CODE" 130
echo "PASS: whatever fails or is stopped leaves the cluster as it was"
