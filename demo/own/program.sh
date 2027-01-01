# Starts the program under test, in a machine and on a laptop.
# usage: sh program.sh before|now   OWN is the folder of these files
# shellcheck shell=sh
exec python3 -B "${OWN:-/opt/own}/jobs.py" "$1"
