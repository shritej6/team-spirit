#!/usr/bin/env bash
# Stands in for `vx` and notes when each call began and ended, its exit code,
# the id that it gave and its words, in the file `calls` beside this script.
BEGAN=$EPOCHREALTIME
OUT=$(vx "$@"); CODE=$?
ID=; [[ $OUT =~ \"id\":\ *\"([^\"]+)\" ]] && ID=${BASH_REMATCH[1]}
printf '%s\t%s\t%s\t%s\t%s\n' "$BEGAN" "$EPOCHREALTIME" "$CODE" "$ID" "$*" >>"${0%/*}/calls"
[ -z "$OUT" ] || printf '%s\n' "$OUT"
exit "$CODE"
