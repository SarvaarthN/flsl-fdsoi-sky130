#!/usr/bin/env bash
# Copy the SKY130A ngspice models out of the iic-osic-tools image into sky130/sky130A.
# Alternatively point the SKY130A environment variable at an existing PDK install
# (e.g. one from volare / open_pdks).
set -euo pipefail
cd "$(dirname "$0")"
IMG=${IMG:-hpretl/iic-osic-tools:latest}
cid=$(docker create "$IMG")
trap 'docker rm -f "$cid" >/dev/null' EXIT
mkdir -p sky130A/libs.tech sky130A/libs.ref/sky130_fd_pr
docker cp "$cid:/foss/pdks/sky130A/libs.tech/ngspice" sky130A/libs.tech/
docker cp "$cid:/foss/pdks/sky130A/libs.ref/sky130_fd_pr/spice" sky130A/libs.ref/sky130_fd_pr/
echo "SKY130A models in $(pwd)/sky130A"
