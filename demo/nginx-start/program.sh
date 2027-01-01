# Runs in the machine that is copied. usage: sh program.sh now|before|cut
# shellcheck shell=sh
exec python3 -B /opt/nginx-start/timed.py draw "$1" >&2
