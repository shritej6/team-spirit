#!/usr/bin/env bash
# Shows that the check for one build can fail: on a cluster that runs only the programs in the
# folder, Virtax's own worker is put back, and that must be refused. So must a folder
# with one file of another build. At the end the cluster runs our programs again.
# For a GitHub runner. usage: test-programs.sh FOLDER
set -euo pipefail
[ $# = 1 ] || { grep -om1 "usage: .*" "$0" >&2; exit 2; }
FOLDER=$(cd "$1" && pwd)
cd "$(dirname "$0")/.."
MUST=virtax-control,virtax-worker,virtax-ingress
OTHER=$(mktemp -d); trap 'rm -rf "$OTHER"' EXIT

check() { sudo python3 scripts/running-programs.py "$FOLDER" --must "$MUST"; }
worker() { # file that becomes the worker
  sudo install -m 0755 "$1" /usr/local/bin/virtax-worker.new
  sudo mv -f /usr/local/bin/virtax-worker.new /usr/local/bin/virtax-worker
  sudo systemctl restart virtax-storage virtax-worker
}
refused() { # what the words of the refusal must contain, command...
  local words=$1 said; shift
  if said=$("$@" 2>&1); then echo "FAIL: not refused: $*" >&2; exit 1; fi
  grep -q "$words" <<<"$said" || { echo "FAIL: refused for another reason: $said" >&2; exit 1; }
}

check
worker /usr/local/bin/virtax-worker.stock
refused "runs another virtax-worker" check
worker "$FOLDER/virtax-worker"
check
cp "$FOLDER"/* "$OTHER"
cp /usr/local/bin/virtax-worker.stock "$OTHER/virtax-worker"
refused "virtax-worker in the folder is not" sudo scripts/install-programs.sh "$OTHER"
scripts/wait-programs.sh "$FOLDER"
echo "PASS: one stock worker is refused, and so is a folder of two builds"
