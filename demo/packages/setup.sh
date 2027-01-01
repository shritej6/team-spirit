# Runs once, in the machine that makes the boot disk: the only one with a network.
# A web server with nginx, OpenSSL and libc as Ubuntu 24.04 came out with them, and
# today's packages in apt's own folder. So apt can update it later without a network.
# shellcheck shell=sh
set -e
export DEBIAN_FRONTEND=noninteractive
HERE=/opt/packages
NAMES="libc6 libc-bin libssl3t64 openssl nginx nginx-common nginx-light"
apt-get update -qq
apt-get install -y -qq nginx-light python3 openssl procps iproute2 >/dev/null
# What a container image has and a server has not: services may not be started, and
# dpkg does not wait for the disk. The second one is a case of its own later.
mv /etc/dpkg/dpkg.cfg.d/docker-apt-speedup "$HERE/container-setting"
cat "$HERE/container-setting"
rm -f /etc/apt/apt.conf.d/docker-clean
first() { # package: the version in the release itself, without later updates
  apt-cache madison "$1" | awk '$6 ~ /^noble\// { print $3; exit }'
}
# shellcheck disable=SC2046,SC2086 # one word for each package
apt-get install -y -qq --allow-downgrades -o Dpkg::Options::=--force-confold \
  $(for name in $NAMES; do echo "$name=$(first "$name")"; done) >/dev/null
rm -f /usr/sbin/policy-rc.d
rm -f /etc/nginx/sites-enabled/default
sed -i 's/^worker_processes .*/worker_processes 2;/' /etc/nginx/nginx.conf
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=demo \
  -keyout /etc/nginx/demo.private -out /etc/nginx/demo.crt 2>/dev/null
cat >/etc/nginx/conf.d/demo.conf <<'N'
server {
  listen 127.0.0.1:443 ssl;
  ssl_certificate /etc/nginx/demo.crt;
  ssl_certificate_key /etc/nginx/demo.private;
  keepalive_timeout 1h;
  send_timeout 1h;
  root /var/www/html;
}
N
echo "a page" >/var/www/html/index.html
head -c 16777216 /dev/urandom >/var/www/html/big
nginx -t -q
apt-get clean
# shellcheck disable=SC2086
apt-get install -y -qq --download-only --only-upgrade $NAMES >/dev/null
# shellcheck disable=SC2086
dpkg-query -W $NAMES >"$HERE/installed"
for deb in /var/cache/apt/archives/*.deb; do
  # shellcheck disable=SC2016 # dpkg-deb fills these in
  dpkg-deb -W --showformat='${Package} ${Version}\n' "$deb"
done >"$HERE/newest"
(cd /var/cache/apt/archives && apt-get download -qq libnginx-mod-stream)
# shellcheck disable=SC2016
dpkg-deb -W --showformat='${Package} ${Version}\n' /var/cache/apt/archives/libnginx-mod-stream_*.deb >"$HERE/module"
# The packages of before too: apt puts a half installed package back to its old version
# first, and a server with a network would fetch that one.
# shellcheck disable=SC2046,SC2086
(cd /var/cache/apt/archives && apt-get download -qq $(for name in $NAMES; do echo "$name=$(first "$name")"; done))
for deb in /var/cache/apt/archives/*.deb; do dpkg-deb --ctrl-tarfile "$deb" | tar -xO ./md5sums; done >"$HERE/known"
# The package of nginx replaces the nginx that runs. A server with systemd allows that by
# itself. Without it, this is the way to allow it that Ubuntu names (man invoke-rc.d).
printf '#!/bin/sh\nexit 0\n' >/usr/sbin/policy-rc.d
chmod 755 /usr/sbin/policy-rc.d
dpkg --version | head -1 >"$HERE/dpkg"
