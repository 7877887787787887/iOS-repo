#!/bin/bash
# Run against a private host-only candidate; never writes to the source.
set -euo pipefail
mode=()
if [[ ${1:-} == --dumb-device ]]; then mode=(--dumb-device); shift; fi
[[ $# == 3 ]] || { echo 'Usage: test-h4-prime-device-package.sh [--dumb-device] TABLET321 ALLOCATOR CANDIDATE' >&2; exit 64; }
here=$(cd "$(dirname "$0")" && pwd)
source=$(realpath -e "$1"); allocator=$(realpath -e "$2"); candidate=$(realpath -e "$3")
pkg="$here/h4-prime-device-package.py"
if (( ${#mode[@]} )); then pkg="$here/h4-dumb-device-package.py"; fi
python3 "$pkg" verify "$source" "$allocator" "$candidate"
python3 "$here/test-h4-prime-device-delta.py" "${mode[@]}" "$source" "$candidate"
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp -a --reflink=auto "$candidate" "$tmp/candidate"
cp "$allocator" "$tmp/bad-allocator"
printf x >> "$tmp/bad-allocator"
if python3 "$pkg" verify "$source" "$tmp/bad-allocator" "$candidate" >"$tmp/reject" 2>&1; then
    echo 'Modified allocator accepted' >&2; exit 1
fi
chmod u+w "$tmp/candidate/SYSTEM-REFERENCE.txt"
printf x >> "$tmp/candidate/SYSTEM-REFERENCE.txt"
if python3 "$pkg" verify "$source" "$allocator" "$tmp/candidate" >"$tmp/reject" 2>&1; then
    echo 'Modified system reference accepted' >&2; exit 1
fi
cp "$candidate/SYSTEM-REFERENCE.txt" "$tmp/candidate/SYSTEM-REFERENCE.txt"
chmod u+w "$tmp/candidate/trial/initrd"
printf x >> "$tmp/candidate/trial/initrd"
if python3 "$pkg" verify "$source" "$allocator" "$tmp/candidate" >"$tmp/reject" 2>&1; then
    echo 'Modified initrd accepted' >&2; exit 1
fi
if python3 "$pkg" build "$source" "$allocator" "$candidate" >"$tmp/reject" 2>&1; then
    echo 'Existing candidate overwritten' >&2; exit 1
fi
python3 "$pkg" verify "$source" "$allocator" "$candidate"
echo 'PASS modified allocator, reference and initrd rejected; existing candidate not overwritten'
echo 'LIMIT host-only candidate; no physical iPad trial performed'
