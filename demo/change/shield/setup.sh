# Runs once, in the machine that makes the boot disk: the only one with a
# network. Installs nginx with a test certificate in front of the order book.
# shellcheck shell=sh
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx-light python3 openssl procps >/dev/null
rm /etc/nginx/sites-enabled/default
sed -i 's/^worker_processes .*/worker_processes 2;/' /etc/nginx/nginx.conf
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=demo \
  -keyout /etc/nginx/demo.private -out /etc/nginx/demo.crt 2>/dev/null
cp /opt/change/shield/nginx.conf /etc/nginx/conf.d/site.conf
nginx -t -q
