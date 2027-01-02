#!/usr/bin/env bash
# Builds the shield's injector with one change: it waits 600 s for a process of nginx, and
# not 5 s. Without that, it refuses the upgrade when it is held for a move. That refusal
# is right, and no customer notices it, but then there is nothing left to move.
# Needs Ubuntu 24.04, as scripts/build-shield.sh. Prints to shield/build-patient/inject.
# usage: patient.sh
set -euo pipefail
cd "$(dirname "$0")/../../shield"
grep -qx '#define LIMIT_US 5000000' agent/inject.c || { echo "the injector has changed" >&2; exit 1; }
mkdir -p build-patient
sed 's/^#define LIMIT_US 5000000$/#define LIMIT_US 600000000/' agent/inject.c |
  gcc -O2 -Wall -Wextra -Werror -Iagent -x c -o build-patient/inject -
