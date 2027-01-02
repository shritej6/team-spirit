#!/usr/bin/env bash
# Says what this computer can do with this project, and what is missing.
# Changes nothing. Exit code 0 when `./run demo` and `./run verify` work.
# usage: doctor.sh
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1
DEMO=yes VERIFY=yes LIVE=yes

good() { printf 'ok       %s\n' "$1"; }
bad() { printf 'missing  %s\n         %s\n' "$1" "$2"; }

GET="Get it from https://www.python.org/downloads, or set PYTHON to a newer one"
echo "For ./run demo and ./run verify"
# Code 0: new enough for all. 1: enough for the demo alone. Any other: too old, or no Python.
VERSION=$("${PYTHON:-python3}" -c 'import sys; print("%d.%d" % sys.version_info[:2]); sys.exit(0 if sys.version_info >= (3, 11) else 1 if sys.version_info >= (3, 9) else 2)' 2>/dev/null)
case $? in
  0) good "Python $VERSION" ;;
  1) VERIFY=no LIVE=no; bad "Python 3.11 or newer for ./run verify (found: $VERSION, enough for ./run demo)" "$GET" ;;
  *) DEMO=no VERIFY=no LIVE=no; bad "Python 3.11 or newer (found: ${VERSION:-none})" "$GET" ;;
esac
if compgen -G 'results/app/*/run.db' >/dev/null; then good "Recorded runs in results/app"
else DEMO=no VERIFY=no; bad "Recorded runs in results/app" "Get the whole repository again"; fi

echo "For ./run live, which makes new runs"
if [ "$(uname -sm)" = "Linux x86_64" ]; then good "Linux on x86-64"
else LIVE=no; bad "Linux on x86-64 (this is $(uname -sm))" "On a Mac, starting a saved machine crashes the Linux VM: https://github.com/boxd-sh/virtax/issues/2030"; fi
if [ -r /dev/kvm ] && [ -w /dev/kvm ]; then good "/dev/kvm"
else LIVE=no; bad "/dev/kvm that you may use" "Turn on nested virtualization, or add yourself to the group kvm"; fi
# 15 and not 16: Linux keeps a part of the memory for itself and does not count it.
if [ -f /proc/meminfo ] && [ "$(awk '/MemTotal/ { print int($2 / 1048576) }' /proc/meminfo)" -lt 15 ]; then
  LIVE=no; bad "16 GB of memory" "Fewer machines at once may still work"; fi
if command -v virtax >/dev/null || [ -x "$HOME/virtax-one/bin/virtax" ]; then good "Virtax"
else LIVE=no; bad "Virtax with our device" "scripts/install-single-node.sh, then scripts/install-vmm.sh"; fi
for TOOL in vx jq; do
  if command -v "$TOOL" >/dev/null; then good "$TOOL"
  else LIVE=no; bad "$TOOL" "scripts/install-single-node.sh installs it"; fi
done
if [ -n "${VIRTAX_API:-}" ] && [ -n "${VIRTAX_API_KEY:-}" ]; then good "VIRTAX_API and VIRTAX_API_KEY are set"
else LIVE=no; bad "VIRTAX_API and VIRTAX_API_KEY" "README.md says how to set them"; fi

echo
[ "$DEMO" = yes ] && echo "./run demo works here." || echo "./run demo does not work here yet."
[ "$VERIFY" = yes ] && echo "./run verify works here." || echo "./run verify does not work here yet."
[ "$LIVE" = yes ] && echo "./run live can work here." || echo "./run live does not work here. Recorded runs need none of it."
[ "$DEMO$VERIFY" = yesyes ]
