# The machine's start command, in the place of demo/power/boot.sh. nginx starts by its
# full path, as Ubuntu's own service does: it runs that path again when its package is
# updated. The loop collects processes that ended, as the init of a server does.
# shellcheck shell=sh
mount -o remount,noatime,noinit_itable / || true
mkdir -p /run/power
/usr/sbin/nginx 2>/run/power/nginx || true
while :; do sleep 1; done
