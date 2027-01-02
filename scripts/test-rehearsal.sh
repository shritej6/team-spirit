#!/usr/bin/env bash
# The rehearsal of the shield on real Virtax. It tries an upgrade plan on a copy of a
# live nginx machine, and changes the live one only when the copy did well. There is one
# good plan (by Claude, if recorded) and three bad ones. Then calls of vx that fail or
# never answer after they made something, and a server that changes meanwhile.
# Also runs the live-upgrade tests inside a machine.
# Needs an x86-64 cluster that can fork (not a Mac: a start from a saved point crashes there), vx, jq,
# python3, and shield/build made for Ubuntu 24.04 with --faults.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
. scripts/images.sh
ARCH=$(vx node list --json | jq -r '[.. | .architecture? // empty] | map(select(. != "")) | first')
[ "$ARCH" = x86-64 ] || { echo "refused: needs an x86-64 cluster, this is $ARCH" >&2; exit 2; }
export PREFIX="${PREFIX:-quantum-ready}"
P="$PREFIX-shield-$$"; M=""; NET=""; TMP=$(mktemp -d); : >"$TMP/said"
cleanup() {
  if [ -n "$M" ]; then
    (remove_left) || true
    vx machine stop "$M" --wait >/dev/null 2>&1 || true
    vx machine remove "$M" --disks all >/dev/null || echo "left over: $M" >&2
  fi
  [ -z "$NET" ] || vx network remove "$NET" >/dev/null || echo "left over: $NET" >&2
  rm -rf "$TMP"
}
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
# state is old before the upgrade and new after it, as the shield itself says.
guest() { vx machine exec "$M" --no-terminal -- "$@"; }
status() { guest python3 /opt/shield/shield.py status --pid "$(guest cat /run/nginx.pid)"; }
state() { status | jq -r .state; }

start_machine() {
  local disk
  NET=$(vx network create --name "$P" --json | jq -r .id)
  disk=$(vx disk from-image "$UBUNTU" --architecture "$ARCH" --name "$P" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  M=$(vx machine create "$disk" --name "$P" --cpus 2 --memory 2G --net "eth0=$NET" --wait --json -- sleep infinity | jq -r .id)
  tar -C shield --exclude=build/src --exclude=build/liboqs --exclude=build/provider --exclude=build/oqs -czf "$TMP/shield.tgz" .
  vx machine fs write "$M" /tmp/shield.tgz --input "$TMP/shield.tgz" >/dev/null
  guest sh -ec '
    mkdir -p /opt/shield && tar -xzf /tmp/shield.tgz -C /opt/shield
    export DEBIAN_FRONTEND=noninteractive
    apt-get update -qq && apt-get install -y -qq nginx-light python3 openssl >/dev/null
    cd /etc/nginx
    openssl req -x509 -newkey rsa:2048 -nodes -days 2 -subj /CN=demo -keyout demo.private -out demo.crt 2>/dev/null
    printf "%s\n" "server { listen 443 ssl; ssl_certificate demo.crt; ssl_certificate_key demo.private; root /var/www/html; keepalive_requests 1000000; }" >conf.d/demo.conf
    echo "a page" >/var/www/html/index.html
    nginx'
}

# One connection opened before everything, used again after each step. By itself nginx
# closes one after 1,000 requests, which is less than this test makes.
hold_connection() {
  guest sh -c 'cat >/tmp/hold.py <<"END"
import sys, time
sys.path.insert(0, "/opt/shield")
from trial import Client
client = Client(("127.0.0.1", 443))
first, n = client.fetch(), 0
while client.fetch() == first:
    n += 1
    open("/tmp/held.new", "w").write(str(n))
    __import__("os").rename("/tmp/held.new", "/tmp/held")
    time.sleep(0.1)
END
    setsid python3 /tmp/hold.py >/tmp/hold.log 2>&1 </dev/null &'
  sleep 2
}
still_held() {
  local a b
  a=$(guest cat /tmp/held); sleep 1; b=$(guest cat /tmp/held)
  [ "$b" -gt "$a" ] || fail "the open connection was lost $1, after $b answers: $(guest cat /tmp/hold.log)"
  echo "open connection still answers $1 ($b answers)"
}

plan() { jq "$1" "$TMP/good.json" >"$TMP/plan.json"; }
# A plan that must be refused for REASON, and must leave the real server old.
refuse() { # NAME, JQ CHANGE, REASON
  plan "$2"
  if python3 shield/rehearse.py "$TMP/plan.json" --machine "$M" >"$TMP/report.json" 2>>"$TMP/said"; then fail "accepted: $1"; fi
  jq -e --arg r "$3" '.refused | any(contains($r))' "$TMP/report.json" >/dev/null || fail "$1: $(cat "$TMP/report.json")"
  [ "$(state)" = old ] || fail "$1 changed the real server"
  echo "refused: $1: $(jq -c .refused "$TMP/report.json")"
}

# Each rehearsal says its own label first. Only what has a label of this script is ever removed.
carrying() { # [KIND]: the ids of what the rehearsals of this script made and did not remove
  local kind mark
  for mark in $(grep -o 'team-spirit-rehearsal=[0-9a-f]*$' "$TMP/said" || true); do
    for kind in ${1:-machine disk network point}; do
      vx "$kind" list --label "$mark" --json | jq -r --arg kind "$kind" '.[$kind + "s"][] | $kind + " " + .id'
    done
  done
}
nothing_left() { local left; grep -q team-spirit-rehearsal= "$TMP/said" || fail "no rehearsal said its label"; left=$(carrying); [ -z "$left" ] || fail "$1: still there: $left"; }

# A vx that does what it is asked, and then goes wrong at the call in $TMP/fault:
# "WORDS fail", "WORDS hang", "WORDS refuse" (not done), or "WORDS run" ($TMP/meanwhile first).
faulty_vx() {
  mkdir -p "$TMP/bin"
  { echo '#!/usr/bin/env bash'; printf 'REAL=%q TMP=%q\n' "$(command -v vx)" "$TMP"
    cat <<'END'
read -r one two how <"$TMP/fault"
if [ "$1 $2" != "$one $two" ]; then exec "$REAL" "$@"; fi
case "$how" in
  refuse) echo "planted: refused" >&2; exit 1 ;;
  run) PATH="$(dirname "$REAL"):$PATH" bash "$TMP/meanwhile" >&2 || exit 1; exec "$REAL" "$@" ;;
esac
"$REAL" "$@" >>"$TMP/made" || exit 1
[ "$how" = fail ] || exec sleep 900
echo "planted: failed after it was made" >&2; exit 1
END
  } >"$TMP/bin/vx"
  chmod +x "$TMP/bin/vx"
}
rehearse_with() { # FAULT: the good plan. A silent call is given up after 60 s, not 300.
  echo "$1" >"$TMP/fault"; : >"$TMP/made"
  PATH="$TMP/bin:$PATH" python3 -c 'import sys; sys.path.insert(0, "shield"); import rehearse, virtax
virtax.PATIENCE, virtax.CLEARING = 60, 30
sys.exit(rehearse.main())' "$TMP/plan.json" --machine "$M" >"$TMP/report.json" 2>>"$TMP/said"
}
refused_with() { # FAULT, REASON
  if rehearse_with "$1"; then fail "accepted with: $1"; fi
  jq -e --arg r "$2" '.applied == false and (.refused | any(contains($r)))' "$TMP/report.json" >/dev/null || fail "$1: $(cat "$TMP/report.json")"
  [ "$(state)" = old ] || fail "$1: the real server was changed"
}
calls_that_go_wrong() {
  local call how reason
  for call in "machine capture" "machine create"; do
    for how in fail hang; do
      reason="planted: failed after it was made"; [ "$how" = fail ] || reason="gave no answer in 60 s"
      refused_with "$call $how" "$reason"
      jq -e .id "$TMP/made" >/dev/null || fail "$call $how: the planted fault came before the thing was made"
      nothing_left "$call $how"
      echo "nothing left after: $call, which made $(jq -r .id "$TMP/made") and then did $how"
    done
  done
  refused_with "machine remove refuse" "still there: machine "
  carrying machine >"$TMP/left"; [ "$(wc -l <"$TMP/left")" = 1 ] || fail "not one machine was left: $(cat "$TMP/left")"
  grep -qF "$(cat "$TMP/left")" "$TMP/report.json" || fail "what was left is not named: $(cat "$TMP/report.json")"
  echo "named, with an error at the end: $(jq -c .refused "$TMP/report.json")"
  remove_left
}
remove_left() { # what the last planted fault left, by its label
  local kind id
  while read -r kind id; do
    [ "$kind" != machine ] || vx machine stop "$id" --force --wait >/dev/null 2>&1 || true
    vx "$kind" remove "$id" >/dev/null
  done < <(carrying)
  nothing_left "after the cleaning of this test"
}

while_it_rehearses() { # COMMANDS in the live machine, while its copy is being made
  printf 'vx machine exec %q --no-terminal -- sh -ec %q\n' "$M" "$1" >"$TMP/meanwhile"
}
servers_that_change() {
  while_it_rehearses 'nginx -s stop; while [ -e /run/nginx.pid ]; do sleep 0.1; done; nginx'
  sh "$TMP/meanwhile"; [ "$(state)" = old ] || fail "a restarted server is not old"
  refused_with "machine create run" "main process (pid, start)"
  echo "refused: a server that was restarted meanwhile: $(jq -c .refused "$TMP/report.json")"
  while_it_rehearses 'echo "server_tokens off;" >/etc/nginx/conf.d/new.conf; nginx -s reload'
  refused_with "machine create run" "configuration (/etc/nginx/conf.d/new.conf)"
  echo "refused: a server with a new setting: $(jq -c .refused "$TMP/report.json")"
  while_it_rehearses 'nginx -s reload'
  rehearse_with "machine create run" || fail "a plain reload: $(cat "$TMP/report.json")"
  [ "$(state)" = new ] || fail "the server did not change after a plain reload"
  echo "applied after a plain reload: $(jq -c '.reply | {took_ms, looked_ms_before}' "$TMP/report.json")"
  nothing_left "servers that change"
}

# The plan that real Claude wrote (scripts/try-planner.sh), when one is recorded.
# It must be an answer to exactly the facts of this machine.
claude_plan() {
  local saved=results/planner-claude.json
  [ -f "$saved" ] || { echo "no recorded plan from Claude: the rules made this one"; return; }
  jq -e --slurpfile now "$TMP/proposal.json" \
    'first(.answers[] | select(.problems == [] and .by != "rules" and .facts == $now[0].facts))' \
    "$saved" >"$TMP/claude.json" || fail "no good plan from Claude for this server"
  jq .plan "$TMP/claude.json" >"$TMP/plan.json"
  echo "rehearsing the plan by $(jq -r .by "$TMP/claude.json"): $(jq -c .groups "$TMP/plan.json")"
}

python3 scripts/tests/test_try_planner.py
start_machine; hold_connection
[ "$(state)" = old ] || fail "the server does not start old"
guest python3 /opt/shield/planner.py 127.0.0.1:443 --rules \
  --openssl "$(status | jq -r .openssl)" >"$TMP/proposal.json"
jq .plan "$TMP/proposal.json" >"$TMP/good.json"
refuse "a plan that locks out older clients" '.groups = .groups[:2]' "would be locked out"
refuse "a plan for another OpenSSL" '.target.version = "3.0.2"' "not 3.0.2"
refuse "a plan with an unknown field" '.command = "reboot"' "exactly these fields"
still_held "after the refused plans"
plan .; claude_plan
faulty_vx; calls_that_go_wrong
still_held "after the calls that went wrong"
python3 shield/rehearse.py "$TMP/plan.json" --machine "$M" >"$TMP/report.json" 2>>"$TMP/said" || fail "the good plan: $(cat "$TMP/report.json")"
jq -c '{applied, reply, held: .facts.during.held_ok}' "$TMP/report.json"
[ "$(state)" = new ] || fail "the real server did not change"
still_held "after the upgrade"
nothing_left "after the upgrade"
servers_that_change
guest sh -c 'cd /opt/shield/tests && python3 -W ignore::ResourceWarning -m unittest test_live' || fail "live tests in the machine"
guest sh -c "cd /opt/shield/tests && IN_VIRTAX=1 SHIELD_CODE=$(git rev-parse HEAD:shield) python3 thousand.py ${UPGRADES:-50} /tmp/upgrades.jsonl 1" || fail "upgrades in the machine"
echo "PASS"
