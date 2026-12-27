# Sourced inside a private ARM64 initramfs build directory.
"$clang/clang" --target=aarch64-linux-gnu -nostdlib -static -fuse-ld=lld \
            -Wl,-z,max-page-size=65536 -x assembler -o first/bin/unload - <<'ASM'
.global _start
_start:
    mov x0, #-1
    mov x1, #-1
    mov x2, #0
    mov x3, #0
    mov x4, #1 // KEXEC_FILE_UNLOAD
    mov x8, #294
    svc #0
    neg x0, x0
    mov x8, #93
    svc #0
ASM
