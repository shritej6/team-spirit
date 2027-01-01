# Runs in the machine: nginx, its customers, then the upgrade that is killed.
# usage: sh program.sh now|before|cut
# shellcheck shell=sh
set -e
nginx
exec python3 -B /opt/upgrade/mission.py draw /run/nginx.pid "/opt/upgrade/steps-$1" "$1" >&2
