# Runs in the machine. usage: sh program.sh "WORDS": those of instant.py, or
# "race before" and "race after" for the planted race of race.py.
# shellcheck shell=sh
set -e
# shellcheck disable=SC2086 # the words are to be apart
set -- $1
if [ "$1" = race ]; then shift; exec python3 -B /opt/instant/race.py "$@" >&2; fi
exec python3 -B /opt/instant/instant.py "$@" >&2
