# Runs once, in the machine that makes the boot disk: the only one with a
# network. Installs nginx with a test certificate, and lists the steps of each kind
# of upgrade by running it once.
# shellcheck shell=sh
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx-light python3 openssl >/dev/null
rm /etc/nginx/sites-enabled/default
sed -i 's/^worker_processes .*/worker_processes 2;/' /etc/nginx/nginx.conf
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=demo \
  -keyout /etc/nginx/demo.private -out /etc/nginx/demo.crt 2>/dev/null
cat >/etc/nginx/conf.d/demo.conf <<'N'
server {
  listen 127.0.0.1:443 ssl;
  ssl_certificate /etc/nginx/demo.crt;
  ssl_certificate_key /etc/nginx/demo.private;
  keepalive_timeout 1h;
  root /var/www/html;
}
N
echo "a page" >/var/www/html/index.html
nginx -t -q
mkdir -p /var/lib/qshield
for how in now before cut; do
  nginx
  until [ -s /run/nginx.pid ]; do sleep 0.1; done
  python3 -B /opt/upgrade/mission.py count /run/nginx.pid "/opt/upgrade/steps-$how" "$how"
  nginx -s stop
  while [ -e /run/nginx.pid ]; do sleep 0.1; done
  rm -rf /var/lib/qshield/* /var/lib/upgrade-cut # every future starts as this did
done
