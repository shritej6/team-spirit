#!/usr/bin/env bash
# Runs the same worlds twice on a cluster of two servers: once undisturbed, and
# once with the second server cut off like a power cut in mid-run. Every world
# must end with the same verdict, none lost and none counted twice.
# usage: test-lost-server.sh PATH_TO_QPU_KO SECOND_ADDRESS WORLDS PARALLEL DIRECTORY
# The second server is down after it: start it again, and install again.
set -euo pipefail
cd "$(dirname "$0")/.."
MODULE=${1:?driver}; SECOND=${2:?second address}; WORLDS=${3:?worlds}; PARALLEL=${4:?parallel}; OUT=${5:?directory}
mkdir -p "$OUT/calm" "$OUT/cut"; OUT=$(cd "$OUT" && pwd)
verdicts() { # writes them to a file: a comparison of two that are missing would find no difference
  jq -c 'select(.state == "passed" or .state == "failed") | [.world, .p, .state]' "$OUT/$1/vote.worlds" | sort >"$OUT/$1.verdicts"
  [ "$(wc -l <"$OUT/$1.verdicts")" -eq "$WORLDS" ] || { echo "FAIL: $1 has $(wc -l <"$OUT/$1.verdicts") verdicts, not $WORLDS" >&2; exit 1; }
}
where() { # the server of each machine seen in the run, until the folder has an end
  while [ ! -e "$OUT/$1/end" ]; do
    vx machine list --json | jq -r '.machines[] | select(.name // "" | startswith("qf-")) | "\(.id) \(.on)"' || true
    sleep 0.3
  done | sort -u >"$OUT/$1/machines"
}
run() { # name
  rm -f "$OUT/$1/end"; where "$1" & WATCH=$!
  OUT="$OUT/$1" scripts/bench-worlds.sh "$MODULE" "$WORLDS" "$PARALLEL" --world-seconds 40 >"$OUT/$1.json"
  touch "$OUT/$1/end"; wait "$WATCH"
  echo "$1: $(jq -r '"\(.worlds_with_a_verdict) worlds in \(.seconds) s"' "$OUT/$1.json"), machines on each server:" \
    "$(awk '{print $2}' "$OUT/$1/machines" | sort | uniq -c | tr -s '\n ' ' ')"
}
cut_off() { # after a third of the undisturbed time, with no goodbye and nothing written out
  sleep "$(jq '.seconds / 3' "$OUT/calm.json")"
  echo "power cut at $(date +%T)"
  ssh -n -o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=2 -o ServerAliveCountMax=2 "$USER@$SECOND" \
    'echo b | sudo tee /proc/sysrq-trigger' >/dev/null 2>&1 || true
}

. scripts/env.sh
run calm
cut_off & CUT=$!
run cut; wait "$CUT"
grep -cE 'said nothing in|did not start' "$OUT/cut/vote.log" | sed 's/$/ worlds had to start again/' || true
verdicts calm; verdicts cut
diff "$OUT/calm.verdicts" "$OUT/cut.verdicts" >"$OUT/cut.diff" || { echo "FAIL: not the same worlds and verdicts" >&2; head "$OUT/cut.diff" >&2; exit 1; }
vx node list
echo "PASS: every world ended with the same verdict, with a server lost in mid-run"
