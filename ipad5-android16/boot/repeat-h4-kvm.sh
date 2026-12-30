#!/usr/bin/env bash
# Fresh two-core H4 VMs, with a combined timing verdict after the last guest.
set -euo pipefail
umask 077
[[ ( $# == 5 || $# == 6 ) && $1 =~ ^([2-9]|1[0-9]|20)$ ]] || {
    echo "Usage: $0 COUNT(2..20) PACKAGE RESPONSIVE_VM H4_FILES NEW_LOG_DIR [SWIZZLE_DRIVER]" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "$0")" && pwd)
package=$(realpath -e "$2")
responsive=$(realpath -e "$3")
panel=$(realpath -e "$4")
report=report-h4-series.py
if [[ $# == 6 ]]; then
    # Balanced four-run cycles. Use only the reviewed conversion driver.
    [[ $(( $1 % 4 )) == 0 && ${J72T_VM_PIN_WORKERS:-0} == 0 && -f $6 && ! -L $6 ]] || {
        echo "Comparison needs a multiple of four, default worker placement and a regular driver" >&2
        exit 2
    }
    candidate=$(realpath -e "$6")
    python3 -I -B - "$here" "$candidate" <<'CHECK'
from pathlib import Path
import runpy
import sys
stage = runpy.run_path(str(Path(sys.argv[1]) / "staged-software-display.py"))
if stage["digest"](Path(sys.argv[2]).read_bytes()) != stage["SWIZZLE"]:
    raise SystemExit("Expected the reviewed H4 swizzle driver")
CHECK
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
        expected=packaged
        if ((i % 4 == 1 || i % 4 == 0)); then
            options+=("J72T_VM_DUAL_DRIVER=$candidate")
            expected=swizzle
        fi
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
