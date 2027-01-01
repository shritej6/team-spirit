#!/usr/bin/env bash
# V3 on real Virtax: a live nginx machine, real copies of its memory, one good
# plan (by Claude, if recorded) and three bad ones. Also runs the live-upgrade
# tests inside a machine.
# Needs an x86-64 cluster that can fork (never the Mac, see AGENTS.md), vx, jq,
# python3, and shield/build made for Ubuntu 24.04 with --faults.
set -euo pipefail
cd "$(dirname "$0")/.."
. scripts/env.sh
ARCH=$(vx node list --json | jq -r '[.. | .architecture? // empty] | map(select(. != "")) | first')
[ "$ARCH" = x86-64 ] || { echo "refused: needs an x86-64 cluster, this is $ARCH" >&2; exit 2; }
export AGENT="${AGENT:-claude}"
P="$AGENT-shield-$$"; M=""; NET=""; TMP=$(mktemp -d)
cleanup() {
  if [ -n "$M" ]; then
    vx machine stop "$M" --wait >/dev/null 2>&1 || true
    vx machine remove "$M" --disks all >/dev/null || echo "left over: $M" >&2
  fi
  [ -z "$NET" ] || vx network remove "$NET" >/dev/null || echo "left over: $NET" >&2
  rm -rf "$TMP"
}
trap cleanup EXIT
fail() { echo "FAIL: $*" >&2; exit 1; }
guest() { vx machine exec "$M" --no-terminal -- "$@"; }
status() { guest python3 /opt/shield/shield.py status --pid "$(guest cat /run/nginx.pid)"; }
state() { status | jq -r .state; }

start_machine() {
  local disk
  NET=$(vx network create --name "$P" --json | jq -r .id)
  disk=$(vx disk from-image docker.io/library/ubuntu:24.04 --architecture "$ARCH" --name "$P" --json | jq -r .id)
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
    printf "%s\n" "server { listen 443 ssl; ssl_certificate demo.crt; ssl_certificate_key demo.private; root /var/www/html; }" >conf.d/demo.conf
    echo "a page" >/var/www/html/index.html
    nginx'
}

# One connection opened before everything, used again after each step.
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
  [ "$b" -gt "$a" ] || fail "the open connection was lost $1: $(guest cat /tmp/hold.log)"
  echo "open connection still answers $1 ($b answers)"
}

plan() { jq "$1" "$TMP/good.json" >"$TMP/plan.json"; }
refuse() { # NAME, JQ CHANGE, REASON
  plan "$2"
  if python3 shield/rehearse.py "$TMP/plan.json" --machine "$M" >"$TMP/report.json"; then fail "accepted: $1"; fi
  jq -e --arg r "$3" '.refused | any(contains($r))' "$TMP/report.json" >/dev/null || fail "$1: $(cat "$TMP/report.json")"
  [ "$(state)" = old ] || fail "$1 changed the real server"
  echo "refused: $1: $(jq -c .refused "$TMP/report.json")"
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
python3 shield/rehearse.py "$TMP/plan.json" --machine "$M" >"$TMP/report.json" || fail "the good plan: $(cat "$TMP/report.json")"
jq -c '{applied, reply, held: .facts.during.held_ok}' "$TMP/report.json"
[ "$(state)" = new ] || fail "the real server did not change"
still_held "after the upgrade"
[ -z "$(vx machine list --json | jq -r '.. | .name? // empty' | grep -- "$AGENT-rehearsal-" || true)" ] || fail "a copy was left"
guest sh -c 'cd /opt/shield/tests && python3 -W ignore::ResourceWarning -m unittest test_live' || fail "live tests in the machine"
guest sh -c "cd /opt/shield/tests && IN_VIRTAX=1 SHIELD_CODE=$(git rev-parse HEAD:shield) python3 thousand.py ${UPGRADES:-50} /tmp/upgrades.jsonl 1" || fail "upgrades in the machine"
echo "PASS"
