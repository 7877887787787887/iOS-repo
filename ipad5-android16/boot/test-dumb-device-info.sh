#!/bin/bash
set -euo pipefail
[[ $# == 1 && -f $1/drv_helpers.c ]] || { echo 'Usage: test-dumb-device-info.sh MINIGBM_SOURCE' >&2; exit 64; }
here=$(cd "$(dirname "$0")" && pwd)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cp "$1/drv_helpers.c" "$tmp/drv_helpers.c"
for patch in minigbm-prime-errno minigbm-prime-device-info minigbm-dumb-device-info; do
    git -C "$tmp" apply --no-index "$here/$patch.patch"
done
python3 - "$tmp" <<'PY'
from pathlib import Path
import sys
p = Path(sys.argv[1]); text = (p / 'drv_helpers.c').read_text()
start = text.index('int drv_dumb_bo_create_ex(')
end = text.index('int drv_dumb_bo_create(', start)
(p / 'dumb-create.inc').write_text(text[start:end])
PY
cc -std=c11 -Wall -Wextra -Werror -Wno-unused-parameter -fsanitize=address,undefined -fno-omit-frame-pointer \
    -I"$tmp" "$here/test-dumb-device-info.c" -o "$tmp/test"
"$tmp/test"
