# Two shots through NVIDIA's decoder, with one of these two calls between them.
# Runs in the machine. usage: sh program.sh clear_corrections|reset_decoder
# shellcheck shell=sh
exec python3 /opt/nvidia/two_shots.py "$1" /dev/qpu0
