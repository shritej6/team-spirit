# Source this file after env.sh. What the script makes has a label of its own, and is
# removed if the script fails or is stopped. After success all of it stays.
# Give "${MINE[@]}" to each `vx` call that makes something. A script that another
# one started leaves the removing to that one: only it knows when all is over.
# at_end CODE, if the script defines it, runs first at every end.
# MADE_BY is the label's value. An empty MADE_BY for a command makes it its own owner.
# shellcheck shell=bash
MADE_HERE=
if [ -z "${MADE_BY:-}" ]; then MADE_HERE=yes; export MADE_BY="$$-$RANDOM$RANDOM$RANDOM"; fi
# shellcheck disable=SC2034 # for the scripts that source this
MINE=(--label "team-spirit-run=$MADE_BY")
trap _end EXIT
# The codes that a shell gives for these signals. `exit` then runs _end.
trap 'exit 129' HUP; trap 'exit 130' INT; trap 'exit 143' TERM

_end() {
  local code=$? kind
  set +e
  trap '' HUP INT TERM # a second Ctrl-C leaves nothing half removed
  ! declare -F at_end >/dev/null || at_end "$code"
  if [ "$code" != 0 ] && [ -n "$MADE_HERE" ]; then
    for kind in machine disk network; do _remove_all "$kind"; done
  fi
}

_remove_all() { # kind. A failed machine that was kept to look inside stays, with its disk.
  local id try
  for id in $(vx "$1" list --label "team-spirit-run=$MADE_BY" --json | jq -r '.[][] | select(.name // "" | startswith("kept-") | not) | .id'); do
    # A thing can still be in use for a moment, so there are three tries.
    for try in 1 2 3; do
      if [ "$1" = machine ]; then vx machine stop "$id" --force --wait >/dev/null 2>&1; fi
      if vx "$1" remove "$id" >/dev/null 2>&1; then continue 2; fi
      sleep "$try"
    done
    echo "left over: $1 $id" >&2
  done
}

clear_runs() { # folder: removes the copies, points and machines of every ledger in it
  local ledger
  for ledger in "$1"/*.db; do
    [ -e "$ledger" ] || continue
    sudo --preserve-env=VIRTAX_API,VIRTAX_API_KEY python3 -m engine clear --ledger "$ledger" || echo "left over: what $ledger names" >&2
  done
}
