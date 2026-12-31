#!/usr/bin/env bash
# Build only for the Python interpreter on the VM host.
set -euo pipefail
cd "$(dirname "$(realpath -e "$0")")"
inc=$(python3 -IB -c 'import sysconfig; print(sysconfig.get_path("include"))')
test -f "$inc/Python.h" || { echo "Missing matching Python development headers" >&2; exit 1; }
tmp=$(mktemp .h4scan-XXXXXXXX)
trap 'rm -f -- "$tmp"' EXIT
cc -std=c11 -O3 -Wall -Werror -fPIC -shared -I"$inc" h4-scan.c -o "$tmp"
mv -T -- "$tmp" _h4scan.so
J72T_VM_NATIVE_SCAN=1 python3 -IB test-h4-scan.py
