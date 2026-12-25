#!/usr/bin/env bash
# Run in a trusted, locally extracted trial ramdisk. No mounts or disk devices.
set -euo pipefail
umask 077
images=$(realpath "${1:?Android export directory}")
root=$PWD
scratch=$(mktemp -d /dev/shm/j72t-test-XXXXXXXX)
wrapper=$(mktemp -d)
trap 'rm -rf -- "$scratch" "$wrapper"' EXIT
export J72T_TEST_BB="$root/bin/busybox"
bb=$J72T_TEST_BB
if [[ $(uname -m) != aarch64 ]]; then
    bb=$wrapper/busybox
    export J72T_TEST_EMULATOR
    J72T_TEST_EMULATOR=$(command -v qemu-aarch64)
    printf '%s\n' '#!/bin/sh' 'exec "$J72T_TEST_EMULATOR" "$J72T_TEST_BB" "$@"' > "$bb"
    chmod 700 "$bb"
fi
cmp init "$images/init"
(cd "$images" && "$bb" sha256sum -c "$root/images.sha256")
check() { "$bb" sh "$root/j72t-preinit" --check-ext4 "$bb" "$1"; }
for name in system vendor; do
    img=$images/$name.img
    [[ -f $img && ! -L $img ]]
    check "$img"
    for offset in 1080 1082 1120; do
        head -c 4096 "$img" > "$scratch/header"
        python3 - "$scratch/header" "$offset" <<'PY'
import sys
offset = int(sys.argv[2])
with open(sys.argv[1], "r+b") as stream:
    stream.seek(offset)
    value = stream.read(1)[0]
    stream.seek(offset)
    stream.write(bytes([value ^ (4 if offset == 1120 else 1)]))
PY
        if check "$scratch/header"; then
            echo "Unexpected acceptance of $name at offset $offset" >&2
            exit 1
        fi
    done
    echo "$name passed clean, invalid magic, dirty and journal recovery checks"
done
"$bb" sh "$root/restore-volatile" "$bb" "$root/templates" "$scratch"
for name in data metadata; do
    e2fsck -fn "$scratch/$name.img"
done
