#!/usr/bin/env bash
# Restarts another server of the cluster at once, as a power cut does: no
# goodbye, and nothing is written out first. usage: cut-power.sh ADDRESS
set -euo pipefail
# It cannot answer, so an error here says nothing.
ssh -n -o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=2 -o ServerAliveCountMax=2 \
  "$USER@${1:?usage: cut-power.sh ADDRESS}" 'echo b | sudo tee /proc/sysrq-trigger' >/dev/null 2>&1 || true
