#!/usr/bin/env bash
# Downloads Google's surface code recordings (315 MB, CC BY 4.0) and unpacks
# those that we use into chip/data. https://doi.org/10.5281/zenodo.6804040
# Needs curl, unzip and md5sum. A second call does nothing when the data is there.
set -euo pipefail
cd "$(dirname "$0")/.."
DATA=chip/data
[ ! -e "$DATA/.ready" ] || exit 0
mkdir -p "$DATA"
ZIP=$(mktemp); trap 'rm -f "$ZIP"' EXIT
curl -fsSL --retry 5 -o "$ZIP" 'https://zenodo.org/records/6804040/files/google_qec3v5_experiment_data.zip?download=1'
echo "a7fd8b481c3087090093106382dc217d  $ZIP" | md5sum -c - >&2
unzip -qo "$ZIP" 'surface_code_b?_d3_r0[13]_*' 'surface_code_b?_d?_r25_*' -d "$DATA"
touch "$DATA/.ready"
