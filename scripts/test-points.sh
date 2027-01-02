#!/usr/bin/env bash
# How many saved points can one Virtax keep at the same time, and what ends first?
# A point is the saved memory and disk of a running machine.
# usage: test-points.sh DIRECTORY PATH_TO_QPU_KO SHAPE
# SHAPE one: a small machine is saved again and again, until a save does not end
# in PATIENCE seconds (58) or MOST points (600) are kept. When Virtax will not
# save it once more, the next machine takes its place. Each save has a new file
# on the disk, unless QUIET=1.
# SHAPE deep: the engine, and a program with 40 random questions that ends at its
# second "yes". 820 points. SHAPE wide: 9 even questions in every order, 511 points.
# The engine is stopped after LIMIT seconds (600).
# Leaves in DIRECTORY: SHAPE.saves, a line for each call that saves or waits;
# SHAPE.host, what the host and the pool use at each tenth point and each 15 s;
# SHAPE.virtax, what Virtax said that is no routine, and SHAPE.end, the outcome.
# An engine that stops with its reason is an outcome. One that says nothing is a failure.
set -euo pipefail
[ $# -ge 3 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/made.sh
mkdir -p "$1"; OUT=$(cd "$1" && pwd); MODULE=$2; SHAPE=$3
[ "$(uname -m)" = x86_64 ] || { echo "refused: only on an x86-64 server" >&2; exit 2; }
vx() { timeout --kill-after=5 "${ANSWER:-30}" vx "$@"; } # in a full pool Virtax may not answer
say() { echo "$(date +%T) $*" >&2; }
SINCE=$(date '+%F %T')
SAMPLER=
WORK=$(mktemp -d)
at_end() {
  [ -z "$SAMPLER" ] || kill "$SAMPLER" 2>/dev/null || true
  virtax_said
  clear_runs "$WORK"
  rm -rf "$WORK"
}

virtax_said() { # with no id of a machine or point, and no address
  # shellcheck disable=SC2024 # the results are to be this user's files
  sudo journalctl -u 'virtax*' --since "$SINCE" --no-pager -o short-iso-precise 2>/dev/null >"$WORK/journal" || true
  { grep -E 'room|segment|short|reports pile up|cannot be frozen| WARN| ERROR' "$WORK/journal" || true; } | clean | cut -c1-400 |
    awk '{ key = $0; sub(/^[^ ]+ /, "", key); gsub(/[0-9]+/, "N", key); if (seen[key]++ < 5) print }' | head -n 400 >"$OUT/$SHAPE.virtax"
}
clean() { sed -E 's/\b(mch|pnt|dsk|lyr|mem|vol|net|org)_[0-9a-f]+/\1_/g; s/\b[0-9]{1,3}(\.[0-9]{1,3}){3}\b/ADDRESS/g; s/^([^ ]+) [^ ]+ /\1 /'; }

timed_vx() { # makes a vx that writes down how long each save and wait takes
  cat >"$WORK/vx" <<V
#!/usr/bin/env bash
case "\$1 \$2" in "machine capture" | "point wait" | "point remove") ;; *) exec vx "\$@" ;; esac
began=\$(date +%s%3N); code=0
timeout ${PATIENCE:-58} vx "\$@" 2>"$WORK/said.\$\$" || code=\$?
[ "\$code" != 124 ] || echo "\$1 \$2 took over ${PATIENCE:-58} s" >>"$WORK/said.\$\$"
cat "$WORK/said.\$\$" >&2
jq -nc --arg call "\$1 \$2" --argjson at "\$began" --argjson code "\$code" --argjson now "\$(date +%s%3N)" --rawfile said "$WORK/said.\$\$" \\
  '{call: \$call, at: (\$at / 1000), seconds: ((\$now - \$at) / 1000), code: \$code}
   + if \$code == 0 then {} else {says: (\$said | gsub("(?<k>mch|pnt|dsk)_[0-9a-f]+"; "\(.k)_") | .[-300:])} end' >>"$OUT/$SHAPE.saves"
rm -f "$WORK/said.\$\$"
exit \$code
V
  chmod +x "$WORK/vx"; : >"$OUT/$SHAPE.saves"; : >"$OUT/$SHAPE.host"
}

kept() { vx point list --json | jq '.points | length'; }

sample() { # what the host and the pool use now
  local workers files
  workers=$(pgrep -d' ' -f virtax || true)
  # shellcheck disable=SC2086 # several processes
  files=$(for pid in $workers; do sudo timeout 5 ls "/proc/$pid/fd" 2>/dev/null; done | wc -l)
  vx cluster pool --json | jq -c --argjson waiting "$(vx machine list --json | jq -c '[.machines[].waiting // empty] | unique' | clean)" \
    --argjson oom "$(sudo dmesg | grep -ci 'out of memory' || true)" --argjson points "$(kept)" --argjson at "$(date +%s)" --argjson machines "$(vx machine list --json | jq '.machines | length')" \
    --argjson files "$files" --argjson processes "$(ps -e --no-headers | wc -l)" --argjson devices "$(find /sys/block | wc -l)" \
    --argjson free_kib "$(awk '/MemAvailable/ {print $2}' /proc/meminfo)" --argjson disk_kib "$(df --output=avail / | tail -1)" \
    --argjson open "$(cut -f1 /proc/sys/fs/file-nr)" \
    'def mib: tonumber / 1048576; {at: $at, points: $points, machines: $machines, pool_mib: ([.volumes[].size | mib] | add),
      pool_used_mib: ([.volumes[].used | mib] | add), pool_kept_for_new_mib: (.reserve | mib), machines_wait_for: $waiting, out_of_memory: $oom, memory_available_mib: ($free_kib / 1024 | floor), host_disk_free_mib: ($disk_kib / 1024 | floor),
      open_files: $open, virtax_files: $files, block_devices: $devices, processes: $processes}' >>"$OUT/$SHAPE.host"
}

# Runs in the background and samples by itself, until at_end stops it.
watch_host() {
  local last=-1 said=0 now
  while sleep 0.5; do
    now=$(kept) || continue
    if [ $((now / 10)) != "$last" ] || [ $((SECONDS - said)) -ge 15 ]; then
      last=$((now / 10)) said=$SECONDS; sample || true
    fi
  done
}

room_made() { # point or none, machine: do saves go on once the ten oldest points are gone?
  local old began=$SECONDS ended=null more=0 next
  head -n 10 "$WORK/points" | while read -r old; do vx point remove "$old" </dev/null >/dev/null || true; done
  say "ten points are removed"; sample
  if [ -n "$1" ]; then ended=true; "$WORK/vx" point wait "$1" --json >/dev/null || ended=false; fi
  while [ "$ended" != false ] && [ "$more" -lt 3 ]; do
    next=$("$WORK/vx" machine capture "$2" --name "points-$$-more-$more" --json | jq -er .id) || break
    echo "$next" >>"$WORK/points"
    "$WORK/vx" point wait "$next" --json >/dev/null || break
    more=$((more + 1))
  done
  jq -nc --argjson ended "$ended" --argjson more "$more" --argjson seconds "$((SECONDS - began))" '{the_save_ended: $ended, more_saves: $more, seconds: $seconds}'
}

save() { # machine, number: sets POINT. 1: refused. 2: did not end
  local code=0 said="$WORK/made"
  POINT=""
  "$WORK/vx" machine capture "$1" --name "points-$$-$2" --json >"$said" || code=$?
  [ "$code" != 124 ] || return 2
  [ "$code" = 0 ] || return 1
  POINT=$(jq -er .id "$said"); echo "$POINT" >>"$WORK/points"
  "$WORK/vx" point wait "$POINT" --json >/dev/null || return 2
}

one() {
  local machine="" count=0 saves=0 why="enough" number=0 after=null waited=null code point
  : >"$WORK/points"
  while [ "$count" -lt "${MOST:-600}" ]; do
    if [ -z "$machine" ]; then
      machine=$(timeout 120 scripts/start-machine.sh "points-$$-$number" "$MODULE" "$WORK/idle.sh") || { why="no new machine started"; break; }
      number=$((number + 1)) saves=0
    fi
    # Each save has something new on the disk. A full pool may stop this write first.
    [ -n "${QUIET:-}" ] || ANSWER=20 vx machine exec "$machine" -- sh -c "echo $count >/count; sync" </dev/null || { [ "$waited" != null ] || waited=$count; }
    code=0; save "$machine" "$count" || code=$?
    case $code in
    0) count=$((count + 1)) saves=$((saves + 1)); [ $((count % 10)) != 0 ] || say "$count points" ;;
    1) [ "$saves" -gt 0 ] || { why="a machine was refused its first save"; break; }; machine="" ;;
    *) why="a save did not end"; break ;;
    esac
  done
  say "$why, with $count points"; sample
  [ -z "$POINT" ] || vx point get "$POINT" --json | jq -c 'del(.id, .name, .machine, .disks)' | clean >"$OUT/$SHAPE.point" || true
  local over=$SECONDS
  [ "$why" != "a save did not end" ] || after=$(room_made "$POINT" "$machine")
  say "removing all"
  while read -r point && [ $((SECONDS - over)) -lt 180 ]; do ANSWER=10 vx point remove "$point" </dev/null >/dev/null 2>&1 || true; done <"$WORK/points"
  sleep 20; sample # does the room come back?
  jq -nc --argjson ended "$count" --argjson machines "$number" --arg why "$why" --argjson waited "$waited" --argjson after "$after" \
    '{shape: "one", saves_that_ended: $ended, machines: $machines, stopped: $why, first_write_that_waited: $waited, after_ten_were_removed: $after}' | tee "$OUT/$SHAPE.end"
}

tree() { # questions, chance of a no, chance of a yes, number of yes that ends it
  local machine code=0 began=$SECONDS
  printf 'DEPTH=%s MOST=%s\n' "$1" "$4" | cat - "$WORK/asks.sh" >"$WORK/program.sh"
  printf '{"coin": {"one_of": ["%s", "%s"]}}' "$2" "$3" >"$WORK/models"
  machine=$(scripts/start-machine.sh "points-$$" "$MODULE" "$WORK/program.sh")
  timeout --signal=INT --kill-after=90 "${LIMIT:-600}" scripts/explore.sh "$machine" "$WORK" run --models "$WORK/models" \
    --vx "$WORK/vx" --worlds 5000 --depth 60 --world-seconds "${WORLD_SECONDS:-90}" || code=$?
  sample
  clean <"$WORK/run.log" | cut -c1-400 | grep -v ' INFO split ' | head -n 200 >"$OUT/$SHAPE.engine" || true
  cp "$WORK/run.worlds" "$OUT/$SHAPE.worlds" 2>/dev/null || true
  # shellcheck disable=SC2024 # the results are to be this user's files
  sudo timeout 30 python3 -m engine report --ledger "$WORK/run.db" >"$WORK/report"
  jq -c --arg shape "$SHAPE" --argjson code "$code" --argjson seconds "$((SECONDS - began))" --argjson left "$(left)" \
    --argjson splits "$(grep -c ' INFO split ' "$WORK/run.log")" --argjson most "$(jq -s 'map(.points) | max' "$OUT/$SHAPE.host")" \
    --arg exact "$(exact "$@")" \
    '{shape: $shape, code: $code, seconds: $seconds, saves_that_ended: $splits, most_points_seen: $most, exact: $exact, left: $left} + .' \
    "$WORK/report" | clean | tee "$OUT/$SHAPE.end"
  check
}

left() { # of the engine's own, by name
  for kind in machine point disk; do vx "$kind" list --json; done | jq -sc '[.[][][] | select(.name // "" | startswith("qf-"))] | length'
}

exact() { # the exact chance of a failure: the last yes came at an even question
  python3 - "$@" <<'P'
import sys
from fractions import Fraction
from math import comb
depth, yes, most = int(sys.argv[1]), Fraction(sys.argv[3]), int(sys.argv[4])
if most > depth:  # fails when all were yes
    print(yes ** depth)
else:
    print(sum(comb(n - 1, most - 1) * yes ** most * (1 - yes) ** (n - most) for n in range(most, depth + 1) if n % 2 == 0))
P
}

check() { # a range that holds the exact chance, and a run that ended by itself with a reason
  jq -e '.code != 124 and .code != 137' "$OUT/$SHAPE.end" >/dev/null || { echo "FAIL: the run stood still" >&2; exit 1; }
  python3 - "$OUT/$SHAPE.end" <<'P'
import json, sys
from fractions import Fraction
end = json.load(open(sys.argv[1]))
low = Fraction(end["failed"])
assert low <= Fraction(end["exact"]) <= low + Fraction(end["unknown"]), "the range does not hold the exact chance"
assert end["stopped"] and end["stopped"]["reason"], "no reason was kept"
P
}

cat >"$WORK/idle.sh" <<'G'
sleep 36000
G
cat >"$WORK/asks.sh" <<'G'
DRAW=4 VERDICT=5
exec 3<>/dev/qpu0 || exit 1
word() { printf '\\%03o\\000\\000\\000' "$1"; }
ask() { printf "$(word "$1")$(word "$2")$(word 0)$(word 0)$(word "${#3}")$3" >&3 || exit 1; }
N=0 YES=0
while [ $N -lt $DEPTH ] && [ $YES -lt $MOST ]; do
  N=$((N + 1))
  ask $DRAW $N coin
  [ "$(cat <&3)" = 0 ] || YES=$((YES + 1))
done
GOOD=1
if [ $MOST -gt $DEPTH ]; then [ $YES != $DEPTH ] || GOOD=0
elif [ $YES = $MOST ] && [ $((N % 2)) = 0 ]; then GOOD=0; fi
ask $VERDICT $GOOD "$YES of $N"
G
timed_vx
sample
watch_host &
SAMPLER=$!
case $SHAPE in
one) one ;;
deep) tree 40 49/50 1/50 2 ;;
wide) tree 9 1/2 1/2 10 ;;
*) echo "no shape $SHAPE" >&2; exit 2 ;;
esac
