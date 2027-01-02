#!/usr/bin/env bash
# The site of two nginx machines on real Virtax, changed while customers use it, and the
# program that changes it is killed. `script` changes one machine after the other, as an
# ordinary script does, and needs only Virtax's own programs: it must leave a mix.
# `change` uses `vx change`, and must leave none. demo/change/shield/trials.py has the rules.
# `film` records a few commands in a terminal instead (film/takes.py), and tests nothing.
# usage: test.sh script|change|film DIRECTORY [TRIALS] [SEED]
# Needs an x86-64 cluster with public ports, vx, jq, python3, and the shield in
# shield/build. DIRECTORY gets what the customers wrote. All machines are removed at the end.
set -euo pipefail
[ $# -ge 2 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
cd "$(dirname "$0")/../../.."
. scripts/env.sh
. scripts/images.sh
. scripts/made.sh
WAY=$1; OUT=$2; TRIALS=${3:-21}; SEED=${4:-1}
P=change-$$; [ "$WAY" != film ] || P=web; PORTS=(); TMP=$(mktemp -d)
at_end() {
  local port kind
  for port in ${PORTS[@]+"${PORTS[@]}"}; do vx port release "$port" >/dev/null || echo "left over: port $port" >&2; done
  for kind in machine disk network; do _remove_all "$kind"; done
  rm -rf "$TMP"
}

make_disks() { # one for the site's machines, one for the customers, whose Python has a newer OpenSSL
  mkdir -p "$TMP/site/shield/build" "$TMP/site/change/shield" "$TMP/customers/shield" "$TMP/customers/change/shield"
  cp shield/*.py "$TMP/site/shield/"
  cp shield/build/{agent.so,inject,oqsprovider.so} "$TMP/site/shield/build/"
  cp demo/change/book.py "$TMP/site/change/"
  cp demo/change/shield/{nginx.conf,setup.sh,start.sh,behind.py} "$TMP/site/change/shield/"
  cp shield/probe.py "$TMP/customers/shield/"
  cp demo/change/client.py "$TMP/customers/change/"
  cp demo/change/shield/customers.py "$TMP/customers/change/shield/"
  SITE_DISK=$(scripts/cached-disk.sh change-site "$UBUNTU" "$TMP/site" 'sh /opt/change/shield/setup.sh')
  CUSTOMERS_DISK=$(scripts/cached-disk.sh change-customers "$PYTHON_SLIM" "$TMP/customers" true)
}

start() { # NAME DISK NETWORK COMMAND...: prints the id of a machine with a copy of the disk
  local disk; disk=$(vx disk copy "$2" --name "$P-$1" "${MINE[@]}" --json | jq -r .id)
  vx disk wait "$disk" >/dev/null
  vx machine create "$disk" --name "$P-$1" "${MINE[@]}" --cpus 1 --memory 1G --net "eth0=$3" --known-as "eth0=$1" \
    --wait --json -- "${@:4}" | jq -r .id
}

open_port() { # MACHINE: sets WHERE, the public address of its nginx
  local answer; answer=$(vx port allocate ports tcp --name "$P" "${MINE[@]}" --to "$1:eth0:443" --json)
  PORTS+=("$(jq -r .id <<<"$answer")")
  WHERE=$(jq -r '"\(.address):\(.port)"' <<<"$answer")
}

make_disks
SITE=$(vx network create --name "$P-site" "${MINE[@]}" --json | jq -r .id)
OUTSIDE=$(vx network create --name "$P-outside" "${MINE[@]}" --json | jq -r .id)
B=$(start b "$SITE_DISK" "$SITE" sh /opt/change/shield/start.sh b)
D=$(start d "$SITE_DISK" "$SITE" sh /opt/change/shield/start.sh d)
A=$(start a "$SITE_DISK" "$SITE" sh /opt/change/shield/start.sh a b:443)
# The customers are in another network and call the public ports, as anyone outside does.
CUSTOMERS=$(start customers "$CUSTOMERS_DISK" "$OUTSIDE" sleep infinity)
PLACES=()
for machine in "$A" "$B" "$D"; do open_port "$machine"; PLACES+=(--site "$WHERE"); done
for _ in $(seq 60); do # until an order would get through both machines
  ! vx machine exec "$A" --no-terminal -- python3 -B /opt/change/shield/behind.py orders >"$TMP/first" 2>&1 || break
  sleep 1
done
jq -e '.a == [] and .b == []' "$TMP/first" >/dev/null || { echo "FAIL: the site does not answer: $(cat "$TMP/first")" >&2; exit 1; }
if [ "$WAY" = film ]; then
  python3 -B demo/change/shield/film/takes.py "$OUT" "$CUSTOMERS" "$P-a=$A=${PLACES[1]}" "$P-b=$B=${PLACES[3]}"
  exit
fi
python3 -B demo/change/shield/trials.py "$WAY" "$OUT" --a "$A" --b "$B" --client "$CUSTOMERS" "${PLACES[@]}" \
  --trials "$TRIALS" --seed "$SEED"
