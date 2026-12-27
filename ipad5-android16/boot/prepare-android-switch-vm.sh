# Sourced from test-staged-nvme.sh in its VM-only scratch directory.
# Reuse the release test with the actual staged Android guest as payload.
build=$ANS_VM_BUILD
helper=$(realpath -e "$VM_SWITCH_INPUTS/orchard/return")
busybox=$(realpath -e "$VM_SWITCH_INPUTS/bin/busybox")
clang=$(realpath -e "$VM_SWITCH_CLANG")
source "$src/prepare-ans-guest.sh"
cmp Image first/orchard/Image
cp guest.gz first/orchard/initrd
cp args first/orchard/cmdline
# Only the disposable guest loads rdinit. Keep the production helper's
# recovery-only command line checks intact. The VM shell opens fds 3,4.
python3 - <<'PY'
from pathlib import Path
line = Path("args").read_bytes()
assert line.startswith(b"root=PARTUUID=") and line.count(b"rdinit=/j72t-preinit ") == 1
assert b"j72t.ans" not in line and b"\0" not in line and len(line) < 2048
Path("cmd.bin").write_bytes(line.rstrip(b"\n")+b"\0")
PY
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
(cd first && find . | cpio --quiet -o -H newc --owner=0:0 | gzip -1 >../sender.gz)
