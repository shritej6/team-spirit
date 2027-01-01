# Runs once, in the machine that makes the boot disk, after demo/upgrade/setup.sh.
# Puts nginx, OpenSSL and libc back to what Ubuntu 24.04 came out with, and keeps
# today's packages in a folder. So a running machine can get a real update, from
# Ubuntu, without a network.
# shellcheck shell=sh
set -e
export DEBIAN_FRONTEND=noninteractive
DEBS=/opt/live/debs
mkdir -p "$DEBS/openssl" "$DEBS/libc" "$DEBS/nginx"
newest() { # folder, packages...
  folder=$1; shift
  (cd "$DEBS/$folder" && apt-get download -qq "$@")
}
newest openssl libssl3t64 openssl
newest libc libc6 libc-bin
newest nginx nginx nginx-common nginx-light
first() { # package: the version in the release itself, without later updates
  apt-cache madison "$1" | awk '$6 ~ /^noble\// { print $3; exit }'
}
# shellcheck disable=SC2046 # one word for each package
apt-get install -y -qq --allow-downgrades -o Dpkg::Options::=--force-confold \
  $(for name in libssl3t64 openssl libc6 libc-bin nginx nginx-common nginx-light; do
    echo "$name=$(first "$name")"; done) >/dev/null
# Customers from another machine, and one who loads a big file slowly.
sed -i 's/listen 127.0.0.1:443 ssl;/listen 443 ssl;/; s/keepalive_timeout 1h;/keepalive_timeout 1h; keepalive_requests 1000000; send_timeout 1h;/' \
  /etc/nginx/conf.d/demo.conf
head -c 67108864 /dev/urandom >/var/www/html/big
nginx -t -q
dpkg-query -W libssl3t64 libc6 nginx >/opt/live/installed
ls "$DEBS"/* >/opt/live/updates
