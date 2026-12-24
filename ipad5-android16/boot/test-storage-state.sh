#!/usr/bin/env bash
# Test only synthetic regular files. Never invoke the PID 1 path.
set -euo pipefail
bb=$(realpath "$1")
guard=$(realpath "$2")
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
truncate -s 1121 fs
put(){ printf '%b' "$2" | dd of=fs bs=1 seek="$1" conv=notrunc status=none; }
check(){
    if "$bb" sh "$guard" --check-ext4 "$bb" fs; then actual=accept; else actual=reject; fi
    [[ $actual == "$1" ]]
    echo "PASS $2 $actual"
}
put 1080 '\x53\xef\x01\x00'
put 1120 '\xc2'
check accept clean
put 1120 '\xc6'
check reject journal-recovery
put 1120 '\xc2'
put 1082 '\x03'
check reject error
put 1082 '\x00'
check reject dirty
put 1080 '\x00\x00\x01\x00'
check reject wrong-magic
put 1080 '\x53\xef'
truncate -s 1120 fs
check reject truncated
