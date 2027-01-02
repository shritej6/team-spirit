# Runs in the machine: the cluster, and the links that break during its election.
# usage: sh program.sh draw|ignore
# shellcheck shell=sh
exec python3 /opt/valkey/cluster.py "$1"
