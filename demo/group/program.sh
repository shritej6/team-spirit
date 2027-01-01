# Runs in each machine of the group. usage: sh program.sh left|right|coin[:CUTS]
# shellcheck shell=sh
cd /opt/group && exec python3 -B group.py "$1"
