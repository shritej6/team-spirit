# Runs in the machine: one recorded shot of Google's chip through NVIDIA's
# decoding server, which is already running when the machine is copied.
# shellcheck shell=sh
cd /opt && exec python3 -m chip.world /opt/recording /dev/qpu0
