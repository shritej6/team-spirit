# Runs in the machine that is copied. usage: sh program.sh "STATE HOW COUNT"
# shellcheck shell=sh disable=SC2086 # three words
exec python3 -B /opt/busy/busy.py draw $1 >&2
