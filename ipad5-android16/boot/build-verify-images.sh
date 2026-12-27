#!/usr/bin/env bash
# Native ARM64 build. Keep the existing pin unless the binary has been reviewed.
set -euo pipefail
[[ $(uname -m) == aarch64 ]] || { echo "Use an ARM64 host" >&2; exit 1; }
src=$(dirname "$(realpath "$0")")
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
gcc -Os -Wall -Wextra -Werror -static -Wl,-z,max-page-size=16384,-z,noexecstack,--build-id=none \
    -s -o "$work/verify-images" "$src/verify-images.c" -lcrypto -ldl -lpthread
python3 -B "$src/test-verify-images.py" "$work/verify-images"
sha256sum "$work/verify-images"
python3 -B - "$src" "$work/verify-images" <<'PY'
import hashlib, runpy, sys
from pathlib import Path
pin = runpy.run_path(str(Path(sys.argv[1]) / "check-ram-boot.py"))["FAST_VERIFIER"]
if hashlib.sha256(Path(sys.argv[2]).read_bytes()).hexdigest() != pin:
    raise SystemExit("Binary differs from reviewed build")
PY
install -m 755 "$work/verify-images" "${1:?Specify output path}"
