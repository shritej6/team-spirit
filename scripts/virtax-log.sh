#!/usr/bin/env bash
# What Virtax's services said, for a job that failed: all that is no routine, and
# the last lines of everything. The routine of storage, network and doors is most
# of the log. The last 100 lines alone did not show why a machine ended.
# journal reads the log of this host. FILE is a log that was saved before.
# usage: virtax-log.sh journal|FILE
set -euo pipefail
[ $# -ge 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
ROUTINE=' INFO (virtax\.storage|virtax_storage|virtax_ingress|virtax_network|virtax_worker::link)'
LOG=$(mktemp); trap 'rm -f "$LOG"' EXIT
if [ "$1" != journal ]; then
  cat "$1" >"$LOG"
elif ! sudo journalctl -u 'virtax*' --no-pager | cat >"$LOG"; then
  echo "Virtax has said nothing: it was not started yet"
  exit 0 # the job has failed already, and for another reason
fi
echo "== without the routine, the last 400 lines"
{ grep -vE "$ROUTINE" "$LOG" || [ $? = 1 ]; } | tail -n 400
echo "== everything, the last 60 lines"
tail -n 60 "$LOG"
