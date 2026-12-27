# Offline load helper only. cmd.bin is the validated null-terminated argument list.
"$clang/clang" --target=aarch64-linux-gnu -nostdlib -static -fuse-ld=lld \
    -Wl,-z,max-page-size=65536 -x assembler -o first/bin/load-android - <<'ASM'
.global _start
_start:
    mov x0, #3
    mov x1, #4
    adr x3, cmd
    adr x2, end
    sub x2, x2, x3
    mov x4, #0
    mov x8, #294 // arm64 kexec_file_load
    svc #0
    neg x0, x0
    mov x8, #93
    svc #0
cmd:
    .incbin "cmd.bin"
end:
ASM
