#!/usr/bin/env bash
# Opt in on an isolated UI checkout. Never silently reuse an experimental backend.
set -euo pipefail
stage=$(cd "$(dirname "$0")/../android-stage" && pwd -P)
src=$(realpath -e "$1")
patch="$stage/minigbm-adbe-pvr.patch"
cd "$src"
if [[ $2 == 0 ]]; then
    if grep -q 'j72-pvr-adbe.h\|j72_create\|j72_map' dumb_driver.c; then
        echo "PowerVR allocator already staged. Use a clean checkout for stock builds." >&2
        exit 1
    fi
    exit 0
fi
[[ $2 == 1 && ( $3 == j72t_ui || $3 == j72t_desktop ) ]] ||
    { echo "J72T_PVR_ALLOCATOR=1 requires --ui or --desktop" >&2; exit 2; }
[[ -f dumb_driver.c && ! -L dumb_driver.c ]]
if ! git apply --no-index --reverse --check "$patch" 2>/dev/null; then
    echo '82349b02b8c1b8221d65377ea92fe602d5d3c04574e4ce0b8227bbec38d953f7  dumb_driver.c' | sha256sum -c -
    git apply --no-index --check "$patch"
fi
for f in j72-pvr-fd.h j72-pvr-adbe.h; do
    [[ ! -L $f ]]
    if [[ -e $f ]]; then
        cmp "$stage/$f" "$f"
    else
        install -m 644 "$stage/$f" "$f"
    fi
done
if ! git apply --no-index --reverse --check "$patch" 2>/dev/null; then
    git apply --no-index "$patch"
fi
git apply --no-index --reverse --check "$patch"
