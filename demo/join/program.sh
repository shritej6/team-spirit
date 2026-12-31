# Runs in the machine: nginx, the receiver, then the sender, which upgrades
# nginx while it runs. usage: sh program.sh right|wrong
# shellcheck shell=sh
set -e
nginx
python3 /opt/join/receiver.py "$1" &
until python3 -c 'import socket; socket.create_connection(("127.0.0.1", 8080), 1)' 2>/dev/null; do sleep 0.1; done
OPENSSL_CONF=/opt/join/client.cnf python3 /opt/join/sender.py "$(cat /run/nginx.pid)" >&2
