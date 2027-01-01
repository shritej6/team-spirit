# The command of a machine: nginx, then its customers, until a file tells them
# what to do. usage: sh program.sh STATE now|cut
# shellcheck shell=sh
mount -o remount,noatime,noinit_itable / || true
# What a real start finds empty: the folder of running programs.
rm -rf /run/live /run/nginx.pid
mkdir -p /run/live
{ python3 -B /opt/live/guest.py driver && nginx && python3 -B /opt/live/guest.py serve "$1" "$2"; } >/run/live/log 2>&1
echo "$?" >/run/live/ended
sleep 7200
