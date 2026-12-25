#!/usr/bin/env bash
# Run before exporting a J72t vendor.img. The report belongs to this image only.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
image=${1:?Expected the vendor image path}
validation=${J72T_VALIDATION_DIR:?Set the base port validation directory}
options=()
if [[ -n ${J72T_KERNEL_CANDIDATE:-} ]]; then
    options+=(--candidate "$J72T_KERNEL_CANDIDATE")
fi
if [[ -n ${J72T_KERNEL_BUILD:-} ]]; then
    options+=(--kernel-build "$J72T_KERNEL_BUILD")
fi
report=$(mktemp "$(dirname "$image")/.vendor-check.XXXXXXXX")
trap 'rm -f -- "$report"' EXIT
python3 -B "$here/check-j72t-storage.py" --validation "$validation" \
    --vendor-image "$image" "${options[@]}" > "$report"
python3 - "$report" <<'PY'
import json
import sys
with open(sys.argv[1]) as source:
    report = json.load(source)
result = report["vendor_image_check"]
print(f"Matched {result['matching_modules']} packaged vendor modules and "
      f"{len(result['load_order'])} load entries against {report['kernel_directory']}.")
if report["missing_userdata_options"]:
    print("Kernel userdata options still missing:", ", ".join(report["missing_userdata_options"]))
PY
mv -T "$report" "$image.drivers.json"
