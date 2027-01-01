# Runs in the machine: the shop, its customers, and what goes wrong.
# usage: sh program.sh before|usual|now
# shellcheck shell=sh
cd /opt/pay && exec python3 -B pay.py "$1"
