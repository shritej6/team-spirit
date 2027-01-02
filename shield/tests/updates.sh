# Runs once in a container of Ubuntu 24.04: nginx, and the packages of libc and
# OpenSSL twice, as the release came out and as they are today. So a running
# nginx can get a real update. usage: sh updates.sh
# shellcheck shell=sh
set -e
export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y -qq nginx-light python3 openssl >/dev/null
first() { # package: the version in the release itself
  apt-cache madison "$1" | awk '$6 ~ /^noble\// { print $3; exit }'
}
# Each pair is the folder and the package: the tests update one folder at a time.
for name in libc:libc6 libc:libc-bin openssl:libssl3t64 openssl:openssl; do
  package=${name#*:}
  mkdir -p "/debs/old/${name%:*}" "/debs/new/${name%:*}"
  (cd "/debs/old/${name%:*}" && apt-get download -qq "$package=$(first "$package")")
  (cd "/debs/new/${name%:*}" && apt-get download -qq "$package")
done
ls /debs/*/*
