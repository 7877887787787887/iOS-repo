#!/usr/bin/env bash
# Run from the J72t AOSP root. Never start a guest or alter a source image.
set -euo pipefail
umask 077
[[ $# == 3 || ( $# == 4 && ( $4 == --window || $4 == --blur ) ) ]] || {
    echo "Usage: $0 SIGNED_HOME_APK FRAMEWORK_OUTPUT PRIVATE_CACHE [--window|--blur]" >&2; exit 2;
}
adapter=roles
if [[ $# == 4 ]]; then adapter=${4#--}; fi
src=$(dirname "$(realpath "$0")")
apk=$(realpath "$1")
framework=$(realpath "$2")/framework.jar
mkdir -p "$3"
cache=$(realpath "$3")
echo "1bb1ad1cdfeeadd6d267b4e61b16e56adc1524b83caca74f71566a06f79c6c73  $apk" | sha256sum -c - >&2
art=out-j72t/soong/dexpreopt_arm64
extensions=out-j72t/target/product/j72t-port/system/system_ext/framework
libs=()
for group in dex_bootjars dex_mainlinejars; do
    invocation="$art/$group/android/system/framework/arm64/boot.invocation"
    while IFS= read -r line; do
        [[ $line == --dex-file=* ]] || continue
        jar=${line#--dex-file=}
        if [[ ${jar##*/} == framework.jar ]]; then jar="$framework"; fi
        libs+=("$jar")
    done < "$invocation"
done
[[ ${#libs[@]} == 45 ]] || { echo 'Unexpected boot class path' >&2; exit 1; }
# Build from the current sources. The DEX cache uses file content, so edits
# automatically invalidate only the changed input.
python3 -B - "$src/stage.py" "$cache" "$adapter" <<'PY'
import os, runpy, sys, tempfile
from pathlib import Path
cache = Path(sys.argv[2])
with tempfile.TemporaryDirectory(dir=cache) as work:
    tmp = Path(work)
    runpy.run_path(sys.argv[1])["compile_library"](Path.cwd(), tmp, True, True, True,
                                                  window=sys.argv[3] in ("window", "blur"),
                                                  blur=sys.argv[3] == "blur")
    os.replace(tmp / "compat.jar", cache / (sys.argv[3] + ".jar"))
PY
libs+=("$extensions/androidx.window.extensions.jar" "$extensions/androidx.window.sidecar.jar" "$cache/$adapter.jar")
python3 -B "$src/scan-launcher.py" --api "$2/api.csv" --cache "$cache/dex" "$apk" "${libs[@]}"
