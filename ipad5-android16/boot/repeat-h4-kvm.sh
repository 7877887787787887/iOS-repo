#!/usr/bin/env bash
# Fresh two-core H4 VMs, with a combined timing verdict after the last guest.
set -euo pipefail
umask 077
[[ $# -ge 5 && $# -le 8 && $1 =~ ^([2-9]|1[0-9]|20)$ ]] || {
    echo "Usage: $0 COUNT(2..20) PACKAGE RESPONSIVE_VM H4_FILES NEW_LOG_DIR [SWIZZLE_DRIVER | --sf-workers ONE_DRIVER TWO_DRIVER | --server-art BUNDLE | --launcher-shadow BUNDLE | --geometry DRIVER SWIZZLE_DRIVER | --small DRIVER GEOMETRY_DRIVER | --tablet-geometry STYLE_BUNDLE GEOMETRY_DRIVER | --tablet-static STYLE_BUNDLE LAYOUT_APK | --tablet-shadows CPU_BUNDLE STYLE_BUNDLE]" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "$0")" && pwd)
package=$(realpath -e "$2")
responsive=$(realpath -e "$3")
panel=$(realpath -e "$4")
report=report-h4-series.py
if [[ $# -gt 5 ]]; then
    # Verify both arms before starting a balanced four-guest cycle.
    [[ $(( $1 % 4 )) == 0 && ${J72T_VM_PIN_WORKERS:-0} == 0 ]] || {
        echo "Comparison needs a multiple of four and default worker placement" >&2
        exit 2
    }
    python3 -I -B - "$here" "${@:6}" <<'CHECK'
from pathlib import Path
import runpy
import sys
here = Path(sys.argv[1])
stage = runpy.run_path(str(here / "staged-software-display.py"))
args = sys.argv[2:]
def pin(raw):
    driver = Path(raw)
    if driver.is_symlink() or not driver.is_file() or driver.stat().st_size != 27109216:
        raise SystemExit("Expected a regular H4 driver")
    return stage["digest"](driver.read_bytes())
if len(args) == 1:
    if pin(args[0]) != stage["SWIZZLE"]:
        raise SystemExit("Expected the reviewed H4 swizzle driver")
elif len(args) == 3 and args[0] == "--sf-workers":
    if [stage["SF_WORKERS"].get(pin(path)) for path in args[1:]] != [1, 2]:
        raise SystemExit("Expected one-worker and two-worker drivers in order")
elif len(args) == 3 and args[0] == "--tablet-shadows":
    style = runpy.run_path(str(here / "h4-tablet-style.py"))
    style["cpu_inventory"](Path(args[1]).absolute())
    style["inventory"](Path(args[2]).absolute())
elif len(args) == 3 and args[0] == "--tablet-static":
    runpy.run_path(str(here / "h4-tablet-style.py"))["inventory"](Path(args[1]).absolute())
    stage["static_progress_apk"](args[2])
elif len(args) == 3 and args[0] == "--tablet-geometry":
    runpy.run_path(str(here / "h4-tablet-style.py"))["inventory"](Path(args[1]).absolute())
    if pin(args[2]) != stage["GEOMETRY"]:
        raise SystemExit("Expected the geometry driver for styled Home")
elif len(args) == 3 and args[0] == "--small":
    if [pin(path) for path in args[1:]] != [stage["SMALL"], stage["GEOMETRY"]]:
        raise SystemExit("Expected small-target and geometry drivers in order")
elif len(args) == 3 and args[0] == "--geometry":
    if [pin(path) for path in args[1:]] != [stage["GEOMETRY"], stage["SWIZZLE"]]:
        raise SystemExit("Expected geometry and conversion drivers in order")
elif len(args) == 2 and args[0] == "--server-art":
    runpy.run_path(str(here / "h4-app-art.py"))["server_inventory"](Path(args[1]))
elif len(args) == 2 and args[0] == "--launcher-shadow":
    runpy.run_path(str(here / "h4-launcher-shadow.py"))["inventory"](Path(args[1]).absolute())
else:
    raise SystemExit("Unexpected comparison inputs")
CHECK
    case $# in
        6) candidate=$(realpath -e "$6") ;;
        7) candidate=$(realpath -e "$7") ;;
        8) candidate=$(realpath -e "$7"); control=$(realpath -e "$8") ;;
    esac
    report=report-h4-apps.py
fi
mkdir -- "$5"
out=$(realpath -e "$5")
logs=()
for ((i=1; i<=$1; i++)); do
    log=$out/guest-$i.log
    logs+=("$log")
    rc=0
    options=()
    expected=series
    if [[ $report == report-h4-apps.py ]]; then
        options+=(J72T_VM_FILES_TEST=1 J72T_VM_PACING=check)
        if ((i % 4 == 1 || i % 4 == 0)); then arm=test; else arm=control; fi
        mode=$#
        if [[ $# -ge 7 ]]; then mode=$6; fi
        case "$mode-$arm" in
            6-test) options+=("J72T_VM_DUAL_DRIVER=$candidate"); expected=swizzle ;;
            6-control|--launcher-shadow-control) expected=packaged ;;
            --launcher-shadow-test) options+=("J72T_VM_LAUNCHER_SHADOW=$candidate"); expected=launcher-shadow ;;
            --server-art-test) options+=("J72T_VM_SERVER_ART=$candidate"); expected=system-server-speed ;;
            --server-art-control) options+=(J72T_VM_SERVER_ART=baseline); expected=system-server-control ;;
            --sf-workers-test) options+=("J72T_VM_DUAL_DRIVER=$candidate"); expected=sf-workers-1 ;;
            --sf-workers-control) options+=("J72T_VM_DUAL_DRIVER=$control"); expected=sf-workers-2 ;;
            --tablet-shadows-test)
                options+=("J72T_VM_TABLET_STYLE=$candidate" J72T_VM_CPU_ICONS=1)
                expected=tablet-cpu-icons ;;
            --tablet-shadows-control)
                options+=("J72T_VM_TABLET_STYLE=$control")
                expected=tablet-style ;;
            --tablet-static-test)
                options+=("J72T_VM_TABLET_STYLE=$candidate" "J72T_VM_STATIC_PROGRESS=$control")
                expected=tablet-static ;;
            --tablet-geometry-test)
                options+=("J72T_VM_TABLET_STYLE=$candidate" "J72T_VM_DUAL_DRIVER=$control")
                expected=tablet-geometry ;;
            --tablet-geometry-control|--tablet-static-control)
                options+=("J72T_VM_TABLET_STYLE=$candidate")
                expected=tablet-style ;;
            --small-test) options+=("J72T_VM_DUAL_DRIVER=$candidate"); expected=small ;;
            --small-control) options+=("J72T_VM_DUAL_DRIVER=$control"); expected=geometry ;;
            --geometry-test) options+=("J72T_VM_DUAL_DRIVER=$candidate"); expected=geometry ;;
            --geometry-control) options+=("J72T_VM_DUAL_DRIVER=$control"); expected=swizzle ;;
        esac
    fi
    env -i HOME="$HOME" PATH="$PATH" LANG=C.UTF-8 \
        QEMU_MODULE_DIR="${QEMU_MODULE_DIR:-}" LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" \
        J72T_VM_PACKAGE="$package" J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1 \
        J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_BOUND_LAUNCH=1 \
        J72T_VM_DIRECT_INIT=1 J72T_VM_PIN_WORKERS="${J72T_VM_PIN_WORKERS:-0}" \
        "${options[@]}" \
        bash "$here/test-h4-kvm.sh" "$responsive" "$panel" > "$log" 2>&1 || rc=$?
    echo "Run $i of $1 returned $rc"
    tail -n 1 "$log"
    # Allow a timing miss only when the individual evidence is complete.
    python3 -I -B - "$here" "$log" "$rc" "$report" "$expected" <<'CHECK'
from pathlib import Path
import runpy
import sys
module = runpy.run_path(str(Path(sys.argv[1]) / sys.argv[4]))
text = Path(sys.argv[2]).read_text()
if sys.argv[5] == "series":
    _, _, row = module["one"](text)
    home = row["home_s"]
else:
    _, driver, home, _ = module["read"](text)
    if driver != sys.argv[5]:
        raise SystemExit("Unexpected driver in comparison")
if int(sys.argv[3]) != int(home >= 30):
    raise SystemExit("Unexpected test exit status")
CHECK
done
python3 -I -B "$here/$report" "${logs[@]}"
