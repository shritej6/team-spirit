# Runs in the machine: nginx, its customers at work, then the one question.
# usage: sh program.sh all|first|fresh
# shellcheck shell=sh
set -e
nginx
until [ -s /run/nginx.pid ]; do sleep 0.1; done
exec python3 -B /opt/same/mission.py /run/nginx.pid /opt/upgrade/steps-before /opt/upgrade/steps-now "$1" >&2
