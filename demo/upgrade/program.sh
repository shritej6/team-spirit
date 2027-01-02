# Runs in the machine: starts nginx and its customers, then asks at which step to
# kill the upgrade, and does it.
# usage: sh program.sh now|before|cut
# shellcheck shell=sh
set -e
nginx
exec python3 -B /opt/upgrade/mission.py draw /run/nginx.pid "/opt/upgrade/steps-$1" "$1" >&2
