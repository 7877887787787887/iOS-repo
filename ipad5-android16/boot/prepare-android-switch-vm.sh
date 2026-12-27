# Sourced from test-staged-nvme.sh in its VM-only scratch directory.
# Reuse the release test with the actual staged Android guest as payload.
build=$ANS_VM_BUILD
if [[ -n ${ORCHARD_VM_SENDER:-} ]]; then
    build=$(realpath -e "$ORCHARD_VM_SENDER")
    python3 -B "$src/check-orchard-sender.py" "$build"
fi
helper=$(realpath -e "$VM_SWITCH_INPUTS/orchard/return")
busybox=$(realpath -e "$VM_SWITCH_INPUTS/bin/busybox")
clang=$(realpath -e "$VM_SWITCH_CLANG")
source "$src/prepare-ans-guest.sh"
if [[ -n ${ORCHARD_VM_SENDER:-} ]]; then
    # QEMU enters the Orchard build. The RAM loader opens the independently
    # verified Android kernel as fd 3 and its matching guest archive as fd 4.
    mv first/orchard/Image sender.Image
    cp Image first/orchard/Image
    mv sender.Image Image
else
    cmp Image first/orchard/Image
fi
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
source "$src/compile-vm-loader.sh"
(cd first && find . | cpio --quiet -o -H newc --owner=0:0 | gzip -1 >../sender.gz)
