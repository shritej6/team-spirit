# The program of each machine of the site: nginx, and the order book behind it.
# usage: start.sh NAME [HOST:PORT]      the nginx of machine b, for machine a only
# shellcheck shell=sh
set -e
nginx
# A new life each time: trials.py ends the book to begin with an empty one. If it ends in the
# middle of a trial, the customers see another life.
while true; do python3 -B /opt/change/shield/behind.py "$@" || true; done
