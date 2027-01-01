# In a fresh container of Ubuntu with a network, for network.py. The repository is in /repo.
# usage: sh network.sh STEP
# shellcheck shell=sh
set -e
mkdir -p /opt/shield
cp /repo/shield/*.py /opt/shield/
for part in upgrade live power packages; do cp -r "/repo/demo/$part" /opt/; done
sh /opt/packages/setup.sh >&2
exec python3 -B /opt/packages/network.py "$1"
