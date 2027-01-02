# The program of each machine of the site: nginx, and the order book behind it.
# usage: start.sh [NEXT_HOST]      NEXT_HOST: machine b, for machine a only
# shellcheck shell=sh
set -e
nginx
exec python3 -B /opt/change/book.py /var/lib/orders "$@"
