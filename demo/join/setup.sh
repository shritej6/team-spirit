# Runs once, in the machine that makes the boot disk: the only one with a network.
# Installs nginx with a test certificate. nginx hands /bits/ to the receiver, and
# tells it by which key exchange the request came.
# shellcheck shell=sh
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx-light python3 openssl >/dev/null
rm /etc/nginx/sites-enabled/default
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj /CN=demo \
  -keyout /etc/nginx/demo.private -out /etc/nginx/demo.crt 2>/dev/null
cat >/etc/nginx/conf.d/demo.conf <<'N'
server {
  listen 127.0.0.1:443 ssl;
  ssl_certificate /etc/nginx/demo.crt;
  ssl_certificate_key /etc/nginx/demo.private;
  keepalive_timeout 1h;
  location / { root /var/www/html; }
  location /bits/ {
    proxy_pass http://127.0.0.1:8080;
    proxy_set_header Key-Exchange $ssl_curve;
  }
}
N
echo "a page" >/var/www/html/index.html
nginx -t -q
python3 - <<'P'
import sys
sys.path.insert(0, "/opt/shield")
from probe import NEW
from trial import CLIENT_CONFIG
open("/opt/join/client.cnf", "w").write(CLIENT_CONFIG.format(module="/opt/shield/build/oqsprovider.so", group=NEW))
P
