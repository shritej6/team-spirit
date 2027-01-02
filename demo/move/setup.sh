# Runs once, in the machine that makes the boot disk, after demo/upgrade/setup.sh.
# The customers are in another machine, so nginx listens on the network too. And each
# of them asks more often on one connection than the 1,000 times that nginx allows.
# shellcheck shell=sh
set -e
sed -i 's/listen 127.0.0.1:443 ssl;/listen 443 ssl; keepalive_requests 10000000;/' /etc/nginx/conf.d/demo.conf
grep -q 'listen 443 ssl; keepalive_requests' /etc/nginx/conf.d/demo.conf
nginx -t -q
