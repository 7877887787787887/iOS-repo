#!/usr/bin/env bash
# Fresh two-core H4 VMs, with a combined timing verdict after the last guest.
set -euo pipefail
umask 077
[[ $# == 5 && $1 =~ ^([2-9]|1[0-9]|20)$ ]] || {
    echo "Usage: $0 COUNT(2..20) PACKAGE RESPONSIVE_VM H4_FILES NEW_LOG_DIR" >&2
    exit 2
}
here=$(cd -- "$(dirname -- "$0")" && pwd)
package=$(realpath -e "$2")
responsive=$(realpath -e "$3")
panel=$(realpath -e "$4")
mkdir -- "$5"
out=$(realpath -e "$5")
logs=()
for ((i=1; i<=$1; i++)); do
    log=$out/guest-$i.log
    logs+=("$log")
    rc=0
    env -i HOME="$HOME" PATH="$PATH" LANG=C.UTF-8 \
        QEMU_MODULE_DIR="${QEMU_MODULE_DIR:-}" LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}" \
        J72T_VM_PACKAGE="$package" J72T_VM_SPLIT_CPUS=1 J72T_VM_SETTINGS_TEST=1 \
        J72T_VM_PACKAGE_DEVICES=1 J72T_VM_RETAIN_SYSTEM=1 J72T_VM_BOUND_LAUNCH=1 \
        J72T_VM_DIRECT_INIT=1 J72T_VM_PIN_WORKERS="${J72T_VM_PIN_WORKERS:-0}" \
        bash "$here/test-h4-kvm.sh" "$responsive" "$panel" > "$log" 2>&1 || rc=$?
    echo "Run $i of $1 returned $rc"
    tail -n 1 "$log"
    # Allow a timing miss only when the individual evidence is complete.
    python3 -I -B - "$here" "$log" "$rc" <<'CHECK'
from pathlib import Path
import runpy
import sys
one = runpy.run_path(str(Path(sys.argv[1]) / "report-h4-series.py"))["one"]
_, _, row = one(Path(sys.argv[2]).read_text())
if int(sys.argv[3]) != int(row["home_s"] >= 30):
    raise SystemExit("Unexpected test exit status")
CHECK
done
python3 -I -B "$here/report-h4-series.py" "${logs[@]}"
