#!/usr/bin/env bash
# What one real server can show of a lost one. The same futures run undisturbed
# and then with a loss, early, in the middle and late:
#   dead    the monitors of all running futures are killed at once
#   still   those monitors stand still for 3 s and go on: a short loss
#   worker  Virtax's worker is stopped for 10 s and started again
#   late    the worker stops near the end and stays away: cleaning comes late
# Every future must end with its undisturbed verdict, counted once, the separate
# checker must agree, and nothing of ours may be left. Then the engine ends by
# Ctrl-C and by a kill, and `clear` must leave nothing. A machine and a disk of
# somebody else stand beside all of it, and must stay.
# It is one server: it cannot show futures that move to another one.
# loss runs the four kinds above, cleanup the two ends and a planted left-over disk.
# usage: test-recovery.sh PATH_TO_QPU_KO DIRECTORY loss|cleanup
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
case $3 in loss | cleanup) ;; *) echo "there is no part $3: say loss or cleanup" >&2; exit 2 ;; esac
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
MODULE=${1:?driver}; OUT=${2:?directory}; PART=${3:?loss or cleanup}
WORLDS=${WORLDS:-60}; SILENT=10; SOCKET=/run/virtax-quantum/engine.sock
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
# The worker must be up again for whatever comes after this script.
trap 'sudo systemctl start virtax-worker' EXIT
FAILED=0
fail() { echo "FAIL: $*" >&2; FAILED=1; }

there() { # every machine, point and disk of this cluster, the monitors with a machine, our socket
  local kind
  for kind in machine point disk; do vx "$kind" list --json | jq -r --arg kind "$kind" '.[][] | "\($kind) \(.id) \(.name)"'; done
  monitors | sed 's/^/monitor of /'
  [ ! -S "$SOCKET" ] || echo "socket"
}
monitors() { # the machine of each monitor that holds one, by the kernel's word
  local pid
  for pid in $(pgrep -x virtax-vmm || true); do
    [ -z "$(sudo find "/proc/$pid/fd" -ignore_readdir_race -lname 'anon_inode:kvm-vm' 2>/dev/null)" ] || echo "$pid"
  done
}
running() { vx machine list --json | jq -r '.machines[] | select(.name // "" | startswith("qf-")) | .id'; }
ended() { # ledger: how many futures have a verdict
  sudo python3 -c 'import sqlite3, sys
try: print(sqlite3.connect(sys.argv[1]).execute("SELECT count(*) FROM worlds WHERE state IN (\"passed\", \"failed\")").fetchone()[0])
except sqlite3.OperationalError: print(0)' "$1"
}
until_ended() { # ledger, how many
  local i; for ((i = 0; i < 1200; i++)); do
    [ ! -e "$1" ] || [ "$(ended "$1")" -lt "$2" ] || return 0
    sleep 0.05
  done
  echo "never $2 futures with a verdict in $1" >&2; return 1
}
monitors_of_ours() { # signal: sends it to the monitors that were not there before
  # As one program, since a future lasts only some seconds. Prints how many.
  sudo python3 - "$1" "$OUT/monitors-before" <<'P'
import os, sys
from pathlib import Path
before, sent = set(Path(sys.argv[2]).read_text().split()), 0
for process in Path("/proc").glob("[0-9]*"):
    try:
        if (process / "comm").read_text().strip() != "virtax-vmm" or process.name in before:
            continue
        if "anon_inode:kvm-vm" in [os.readlink(link) for link in (process / "fd").iterdir()]:
            os.kill(int(process.name), int(sys.argv[1]))
            sent += 1
    except (FileNotFoundError, ProcessLookupError):
        pass  # it ended while we looked
print(sent)
P
}

lose() { # kind, ledger, after how many futures; writes when, and the machines there
  local hit=all
  until_ended "$2" "$3"
  # Nothing says which machine a monitor runs, so those there just before and
  # just after are noted: each future that is started again must be one of them.
  running >"$OUT/lost"; date +%s.%N >"$OUT/at"
  case $1 in
    dead) hit=$(monitors_of_ours 9); running >>"$OUT/lost" ;;
    still) hit=$(monitors_of_ours 19); running >>"$OUT/lost"; sleep 3; monitors_of_ours 18 >/dev/null ;;
    worker) sudo systemctl stop virtax-worker; sleep 10; sudo systemctl start virtax-worker ;;
    late) sudo systemctl stop virtax-worker; sleep 45; sudo systemctl start virtax-worker ;;
  esac
  echo "$1 after $3 futures: $hit monitors"
}

compare() { # name, kind: one line of JSON about the run, and whether all was right
  sudo python3 - "$OUT" "$1" "$2" <<'P'
import json, sqlite3, sys
from pathlib import Path
sys.path.insert(0, ".")
from engine.tests.test_lost import problems, story, verdicts
out, name, kind = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
calm, cut = out / "calm/vote.db", out / name / "vote.db"
at, lost = float((out / "at").read_text()), (out / "lost").read_text().split()
wrong = problems(calm, cut, at, lost)
if kind in ("worker", "late"):  # a start that failed is tried again, and had no machine yet
    wrong = [one for one in wrong if "started again" not in one]
given_up = []
if kind == "late":  # longer than three waits for silence: one that began in it may be lost three times
    log = (out / name / "vote.log").read_text()
    given_up = [world for (world,) in sqlite3.connect(cut).execute("SELECT name FROM worlds WHERE state = 'silent'")
                if log.count(f" {world} gave no verdict in ") == 3]
    wrong = [one for one in wrong if one not in [f"{world} has no result" for world in given_up]]
told = story(cut, at, lost)
told["unknown_after_three_losses"] = given_up
told["ended_before"] = len(told["ended_before"])
told["lost_in_mid_run"] = sorted(set(told.pop("on_the_lost_machines")) & set(told["started_again"]))
told["questions_of_given_up_machines_refused"] = (out / name / "vote.log").read_text().count("has had its verdict")
if kind == "dead" and not told["lost_in_mid_run"]:
    wrong.append("no future was lost, so this shows nothing")
print(json.dumps({"run": name, "futures": len(verdicts(cut)), "seconds": float((out / name / "vote.seconds").read_text()),
                  **told, "checker": json.loads((out / name / "vote.checked").read_text())["ok"], "problems": wrong}))
sys.exit(bool(wrong) or len(verdicts(cut)) + len(given_up) != len(verdicts(calm)))
P
}
nothing_left() { # name
  there | sort >"$OUT/$1.after"
  diff "$OUT/before" "$OUT/$1.after" >"$OUT/$1.left" || { fail "$1: not as before (< gone, > left)"; cat "$OUT/$1.left" >&2; }
}
run() { # name, kind, after how many futures
  local LOSS="" machine
  mkdir -p "$OUT/$1"
  if [ "$2" != calm ]; then lose "$2" "$OUT/$1/vote.db" "$3" & LOSS=$!; fi
  machine=$(scripts/start-machine.sh "$1-$$" "$MODULE" "$OUT/program.sh")
  scripts/explore.sh "$machine" "$OUT/$1" vote --models "$OUT/models.json" --worlds "$WORLDS" --world-seconds "$SILENT" || fail "$1 did not end well"
  [ -z "$LOSS" ] || wait "$LOSS" || fail "$1: the loss did not happen"
  if [ "$2" = late ]; then # what the engine could not remove while the worker was away, it named
    there | sort | comm -13 "$OUT/before" - >"$OUT/$1/left-before-clear"
    sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$OUT/$1/vote.db" || fail "$1: clear failed"
  fi
  nothing_left "$1"
  if [ "$2" = calm ]; then jq -c --argjson seconds "$(cat "$OUT/calm/vote.seconds")" \
    '{run: "calm", futures: (.worlds.passed + (.worlds.failed // 0)), seconds: $seconds}' "$OUT/calm/vote.json" >"$OUT/line"
  else compare "$1" "$2" >"$OUT/line" || fail "$1 is not as undisturbed"; fi
  tee -a "$OUT/recovery.jsonl" <"$OUT/line"
}

plant() { # a machine and a disk of somebody else
  local disk
  disk=$(vx disk from-image "$BUSYBOX" --architecture x86-64 --name "somebody-$$" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  vx disk copy "$disk" --name "somebody-else-$$" --json | jq -r .id >"$OUT/foreign-disk"
  vx machine create "$disk" --name "somebody-$$" --cpus 1 --memory 128M --wait --json -- sleep 7200 | jq -r .id >"$OUT/foreign-machine"
}
still_answers() { vx machine exec "$(cat "$OUT/foreign-machine")" -- echo "somebody's machine still answers"; }

ends_by() { # signal: the engine ends by it in mid-run, and then `clear`
  local name=ended-by-$1 machine ledger engine
  mkdir -p "$OUT/$name"; ledger=$OUT/$name/vote.db
  machine=$(scripts/start-machine.sh "$name-$$" "$MODULE" "$OUT/program.sh")
  # A shell's child in the background ignores Ctrl-C, unless it is told not to.
  # shellcheck disable=SC2024 # the log is to be this user's file
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -c 'import os, signal, sys
signal.signal(signal.SIGINT, signal.SIG_DFL); os.execvp("python3", ["python3", "-m", "engine", *sys.argv[1:]])' \
    explore --ledger "$ledger" --machine "$machine" --models "$OUT/models.json" --worlds "$WORLDS" >"$OUT/$name/out" 2>"$OUT/$name/log" & engine=$!
  vx machine exec "$machine" -- touch /go
  until_ended "$ledger" 10
  sudo pkill "-$1" -f "^python3 -m engine [e]xplore --ledger $ledger" || fail "$name: no engine to end"
  wait "$engine" || echo "$name: the engine ended with $?"
  there | sort | comm -13 "$OUT/before" - >"$OUT/$name/left-before-clear"
  [ -s "$OUT/$name/left-before-clear" ] || fail "$name left nothing, so clear shows nothing"
  sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$ledger" 2>>"$OUT/$name/log" || fail "$name: clear failed"
  nothing_left "$name"
  jq -nc --arg run "$name" --argjson futures "$(ended "$ledger")" --argjson left "$(wc -l <"$OUT/$name/left-before-clear")" \
    --argjson after "$(grep -c '^>' "$OUT/$name.left" || true)" '{run: $run, futures: $futures, left_before_clear: $left, left_after_clear: $after}' | tee -a "$OUT/recovery.jsonl"
}

python3 demo/vote/models.py model >"$OUT/models.json"
# The vote program, slowed down: a future must last long enough to be lost in it.
# shellcheck disable=SC2016 # $WRONG belongs to that program
sed 's/^if \[ -z "$WRONG" \]/sleep 2; &/' demo/vote/program.sh >"$OUT/program.sh"
grep -q '^sleep 2; if' "$OUT/program.sh" || { echo "the vote program changed: no place to slow it down" >&2; exit 1; }
plant
monitors >"$OUT/monitors-before"; there | sort >"$OUT/before"
case $PART in
loss)
  run calm calm 0
  for KIND in dead still worker; do
    run "$KIND-early" "$KIND" 2; run "$KIND-middle" "$KIND" $((WORLDS / 2)); run "$KIND-late" "$KIND" $((WORLDS - 4))
  done
  run late-cleaning late $((WORLDS - 4)) ;;
cleanup)
  ends_by INT; ends_by KILL
  # The look itself must notice what is left: a disk that nobody removes, and one that is gone.
  vx disk copy "$(cat "$OUT/foreign-disk")" --name "qf-forgotten" --json | jq -r .id >"$OUT/forgotten"
  (nothing_left planted) 2>/dev/null; [ -s "$OUT/planted.left" ] || fail "a disk left behind was not noticed"
  vx disk remove "$(cat "$OUT/forgotten")" >/dev/null ;;
esac
still_answers || fail "somebody's machine is gone"
[ "$FAILED" = 0 ] || exit 1
echo "PASS: $PART"
