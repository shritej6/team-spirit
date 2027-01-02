# Runs in the machine: starts nginx, lets its customers work, then asks the one
# question at which the machine is saved.
# usage: sh program.sh all|first|fresh
# shellcheck shell=sh
set -e
nginx
until [ -s /run/nginx.pid ]; do sleep 0.1; done
exec python3 -B /opt/same/mission.py /run/nginx.pid /opt/upgrade/steps-before /opt/upgrade/steps-now "$1" >&2
