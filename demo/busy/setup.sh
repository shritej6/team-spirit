# Runs once, for the folder and for the boot disk: nginx and the shield as in
# demo/upgrade, then the settings of a busy server, and the steps taken down again.
# shellcheck shell=sh
set -e
sh /opt/upgrade/setup.sh
openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 30 -subj /CN=demo \
  -keyout /etc/nginx/demo.private -out /etc/nginx/demo.crt 2>/dev/null
sed -i 's/worker_connections .*/worker_connections 4096;/' /etc/nginx/nginx.conf
echo 'worker_rlimit_nofile 65536;' >>/etc/nginx/nginx.conf
cat >/etc/nginx/conf.d/busy.conf <<'N'
ssl_session_cache shared:TLS:20m;
ssl_session_timeout 1d;
ssl_session_tickets off;
N
nginx -t -q
for how in now before cut; do
  nginx
  until [ -s /run/nginx.pid ]; do sleep 0.1; done
  python3 -B /opt/upgrade/mission.py count /run/nginx.pid "/opt/upgrade/steps-$how" "$how"
  nginx -s stop
  while [ -e /run/nginx.pid ]; do sleep 0.1; done
  rm -rf /var/lib/qshield/* /var/lib/upgrade-cut
done
