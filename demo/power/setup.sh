# Runs once, in the machine that makes the boot disk, after demo/upgrade/setup.sh:
# takes down the steps of each planted fault.
# shellcheck shell=sh
set -e
nginx
until [ -s /run/nginx.pid ]; do sleep 0.1; done
for how in config page part; do python3 -B /opt/power/inside.py count "$how"; done
nginx -s stop
while [ -e /run/nginx.pid ]; do sleep 0.1; done
