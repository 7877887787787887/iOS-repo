#!/bin/bash
# Exercise the actual patched function with controlled ioctl and cleanup results.
set -euo pipefail
[[ $# == 1 && -f $1/drv_helpers.c ]] || { echo 'Usage: test-prime-errno.sh MINIGBM_SOURCE' >&2; exit 64; }
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp "$1/drv_helpers.c" "$tmp/drv_helpers.c"
git -C "$tmp" apply --no-index "$here/minigbm-prime-errno.patch"
python3 - "$tmp" <<'PY'
from pathlib import Path
import sys
root = Path(sys.argv[1])
source = (root / 'drv_helpers.c').read_text()
start = source.index('int drv_prime_bo_import(')
end = source.index('void *drv_dumb_bo_map(', start)
(root / 'prime-import.inc').write_text(source[start:end])
PY
cc -std=c11 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$tmp" "$here/test-prime-errno.c" -o "$tmp/test"
"$tmp/test"
