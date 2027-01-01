# The machine's start command, the same at the first start and after a power
# cut: nginx starts, or not. A machine whose nginx failed stays, to be looked at.
# shellcheck shell=sh
mount -o remount,noatime,noinit_itable / || true
mkdir -p /run/power
nginx 2>/run/power/nginx || true
exec sleep 86400
