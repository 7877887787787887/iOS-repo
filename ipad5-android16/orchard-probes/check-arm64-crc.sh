#!/usr/bin/bash
# Validate optional ARMv8 CRC instructions against standard check values.
# Build as an unprivileged user and keep all artifacts temporary.
set -euo pipefail
[[ $(uname -m) == aarch64 && $EUID != 0 ]]
ulimit -c 0
work=$(mktemp -d)
trap 'rm -f "$work/check.o" "$work/check"; rmdir "$work"' EXIT
as -o "$work/check.o" - <<'ASM'
.arch armv8-a+crc
.global _start
.text
_start:
    adr x1, digits
    ldr x2, [x1]
    ldrb w3, [x1, #8]
    mov w4, #-1
    crc32x w5, w4, x2
    crc32b w5, w5, w3
    mvn w5, w5
    ldr w6, =0xcbf43926
    cmp w5, w6
    b.ne fail
    crc32cx w5, w4, x2
    crc32cb w5, w5, w3
    mvn w5, w5
    ldr w6, =0xe3069283
    cmp w5, w6
    b.ne fail
    mov x0, #0
    b finish
fail:
    mov x0, #1
finish:
    mov x8, #93
    svc #0
.balign 8
digits: .ascii "123456789"
ASM
ld -static -z noexecstack -z max-page-size=16384 -o "$work/check" "$work/check.o"
"$work/check"
echo "PASS CRC32 and CRC32C on $(uname -r)"
