#!/bin/bash
set -euo pipefail
umask 077
workspace=${J72T_WORK:?Set J72T_WORK to the Android workspace}
cd "$workspace"
source_tar=$1
overlay=$2
kernel_zip=$3
private_zip=$4
device=aosp/device/apple/j72t-port
mkdir -p "$device" kernel inputs first-stage
tar -xf "$source_tar" -C "$device"
cp -a "$overlay/." "$device/"
for path in AndroidProducts.mk BoardConfig.mk j72t_ui.mk scripts/build-j72t-vendor.sh scripts/test_vendor_product.py; do
    sed 's/\r$//' "$overlay/$path" > "$device/$path"
done
printf '%s  %s\n' "${J72T_KERNEL_SHA256:?Set the verified kernel archive digest}" "$kernel_zip" |
    sha256sum -c
unzip -oq "$kernel_zip" -d kernel
(cd kernel && sha256sum --check --strict SHA256SUMS)
fdtget -t s kernel/s8003-j72t.dtb / compatible
printf '%s  %s\n' "${J72T_INPUTS_SHA256:?Set the verified private input digest}" "$private_zip" |
    sha256sum -c
unzip -oq "$private_zip" -d inputs
python3 - <<'PY'
import hashlib
import json
from pathlib import Path

root = Path("inputs")
manifest = json.loads((root / "checksums.json").read_text())
for name, digest in manifest.items():
    actual = hashlib.sha256((root / name).read_bytes()).hexdigest()
    if actual != digest:
        raise SystemExit(f"Build input checksum mismatch: {name}")
print(f"Verified {len(manifest)} private input files")
PY
cmp inputs/vulkan/Android.bp "$device/android-stage/vulkan-prebuilt.bp.in"
python3 "$device/scripts/stage_j72s_firmware.py" stage inputs/firmware inputs/verified-firmware
bash -n "$device/scripts/build-j72t-vendor.sh"
python3 -m unittest discover -s "$device/scripts" -p test_vendor_product.py