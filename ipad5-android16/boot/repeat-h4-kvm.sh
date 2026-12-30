#!/usr/bin/env bash
# Fresh two-core H4 VMs, with a combined timing verdict after the last guest.
set -euo pipefail
umask 077
[[ $# -ge 5 && ($# -le 8 || ( $# == 9 && $6 == --tablet-apps )) && $1 =~ ^([2-9]|1[0-9]|20)$ ]] || {
    echo "Usage: $0 COUNT(2..20) PACKAGE RESPONSIVE_VM H4_FILES NEW_LOG_DIR [SWIZZLE_DRIVER | --sf-workers ONE_DRIVER TWO_DRIVER | --server-art BUNDLE | --launcher-shadow BUNDLE | --geometry DRIVER SWIZZLE_DRIVER | --small DRIVER GEOMETRY_DRIVER | --tablet-geometry STYLE_BUNDLE GEOMETRY_DRIVER | --tablet-static STYLE_BUNDLE LAYOUT_APK | --tablet-shadows CPU_BUNDLE STYLE_BUNDLE | --tablet-canvas CANVAS_BUNDLE [LAYOUT_APK] | --tablet-apps CANVAS_BUNDLE LAYOUT_APK APP_BUNDLE]" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "$0")" && pwd)
package=$(realpath -e "$2")
responsive=$(realpath -e "$3")
panel=$(realpath -e "$4")
report=report-h4-series.py
deadline=()
classic=${J72T_VM_CLASSIC_TOUCH-}
if [[ -n ${J72T_VM_CLASSIC_TOUCH+x} ]]; then
    [[ ($# == 8 && $6 == --tablet-canvas) || ($# == 9 && $6 == --tablet-apps) ]] || exit 2
    [[ $classic == /* && -f $classic && ! -L $classic ]] || exit 2
    [[ $(sha256sum < "$classic") == "34e614274d39466d726b9185af044d256608a8690331cac8162323fc4378fc0f  -" ]] || exit 2
fi
if [[ $# -gt 5 ]]; then
    # Canvas repeatability uses one fixed profile and the complete swipe
    # deadline. Comparative runs need balanced four-guest cycles.
    if [[ $# -ge 7 && ( $6 == --tablet-canvas || $6 == --tablet-apps ) ]]; then
        deadline=(--require-drawer)
    elif (( $1 % 4 )); then
        echo "Comparison needs a multiple of four" >&2
        exit 2
    fi
    [[ ${J72T_VM_PIN_WORKERS:-0} == 0 ]] || exit 2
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
elif len(args) == 4 and args[0] == "--tablet-apps":
    runpy.run_path(str(here / "h4-tablet-style.py"))["canvas_inventory"](Path(args[1]).absolute())
    stage["static_progress_apk"](args[2])
    runpy.run_path(str(here / "h4-app-canvas.py"))["inventory"](Path(args[3]).absolute())
elif len(args) in (2, 3) and args[0] == "--tablet-canvas":
    runpy.run_path(str(here / "h4-tablet-style.py"))["canvas_inventory"](Path(args[1]).absolute())
    if len(args) == 3:
        stage["static_progress_apk"](args[2])
elif len(args) == 2 and args[0] == "--launcher-shadow":
    runpy.run_path(str(here / "h4-launcher-shadow.py"))["inventory"](Path(args[1]).absolute())
else:
    raise SystemExit("Unexpected comparison inputs")
CHECK
    case $# in
        6) candidate=$(realpath -e "$6") ;;
        7) candidate=$(realpath -e "$7") ;;
        9) candidate=$(realpath -e "$7"); control=$(realpath -e "$8"); apps=$(realpath -e "$9") ;;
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
            --tablet-apps-test|--tablet-apps-control)
                options+=("J72T_VM_TABLET_STYLE=$candidate" J72T_VM_CPU_ICONS=1 J72T_VM_LAUNCHER_CANVAS=1
                          "J72T_VM_STATIC_PROGRESS=$control" "J72T_VM_APP_CANVAS=$apps")
                expected=tablet-canvas-apps ;;
            --tablet-canvas-test|--tablet-canvas-control)
                options+=("J72T_VM_TABLET_STYLE=$candidate" J72T_VM_CPU_ICONS=1 J72T_VM_LAUNCHER_CANVAS=1)
                expected=tablet-canvas
                if [[ $# == 8 ]]; then
                    options+=("J72T_VM_STATIC_PROGRESS=$control")
                    expected=tablet-canvas-static
                fi ;;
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
    if [[ -n $classic ]]; then
        options+=("J72T_VM_CLASSIC_TOUCH=$classic")
        expected+=-z2-gen2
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
python3 -I -B "$here/$report" "${deadline[@]}" "${logs[@]}"
