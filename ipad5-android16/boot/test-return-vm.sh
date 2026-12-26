#!/usr/bin/env bash
# Run only inside an isolated ARM64 guest. No host devices or installed boot files.
set -euo pipefail
umask 077
mode=immediate
src=$(dirname "$(realpath "$0")")
profile=development
if [[ ${1:-} == --startup ]]; then profile=startup; shift; fi
if [[ ${1:-} == --trace-stage ]]; then profile=trace; shift; fi
if [[ ${1:-} == --wrong-board || ${1:-} == --empty-hmb || ${1:-} == --missing-disk ]]; then
    mode=${1#--}
    guarded=$(realpath "$2")
    shift 2
fi
if [[ ${1:-} == --timer ]]; then mode=timer; shift; fi
[[ $# == 4 ]] || { echo "Expected TIMER.gz ORCHARD.gz HELPER BUSYBOX" >&2; exit 2; }
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
mkdir -p "$tmp"/{first,second}/{dev,proc,sys,bin} "$tmp/first/orchard"
cp "$1" "$tmp/timer.gz"
gzip -dc "$2" > "$tmp/first/orchard/Image"
install -m755 "$3" "$tmp/first/orchard/return"
install -m755 "$4" "$tmp/first/bin/busybox"
cd "$tmp"
if [[ $profile != development ]]; then
    echo 'f0faffe10baa1865639b337f002f8358292b27e6615227db8dc306f9c0ac2923  timer.gz' | sha256sum -c -
else
    echo 'e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8  timer.gz' | sha256sum -c -
fi
sha256sum --strict -c - <<'SUMS'
1f52f555e49587d7f09e2446af1af7af2968a24caa3c0123ca14fdddcda93577  first/orchard/Image
053fe24869189888f1128f33fa15f981339c0f2fd890c3016c4148f425dfa3a2  first/orchard/return
61781806ad3650b0b9d2b3fc6971e2bffdca967af1a95375abd0578bafff14fb  first/bin/busybox
SUMS
gzip -dc timer.gz > Image
cp first/bin/busybox second/bin/
for stage in first second; do
    ln -s busybox "$stage/bin/sh"
    cat > "$stage/init" <<'GUEST'
#!/bin/sh
set -eu
export PATH=/bin
bb=/bin/busybox
$bb mount -t devtmpfs devtmpfs /dev
$bb mount -t proc proc /proc
$bb mount -t sysfs sysfs /sys
exec >/dev/kmsg 2>&1
GUEST
    chmod 755 "$stage/init"
done
cat >>first/init <<'GUEST'
echo STARTED-$($bb uname -r)-FIRST
cd /orchard
./return load
[ "$($bb cat /sys/kernel/kexec/loaded)" = 1 ]
echo LOADED-$($bb cat /sys/kernel/kexec/loaded)-RETURN
: >armed
GUEST
args=()
cmdline='arm64.nomops rdinit=/init nr_cpus=1 panic=1 nokaslr'
if [[ $mode == timer ]]; then
    # Keep QEMU hardware. Supply only the two board strings queried by the timer.
    qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb \
        -cpu max -smp 1 -m 768 -nodefaults -display none -nic none
    test "$(fdtget virt.dtb / compatible)" = linux,dummy-virt
    fdtput -t s virt.dtb / compatible linux,dummy-virt apple,j72t apple,s8003
    args=(-dtb virt.dtb)
    cmdline+=' j72t_return=300'
    cat >>first/init <<'GUEST'
while :; do
    read uptime idle </proc/uptime
    echo WAITING-${uptime%.*}-SECONDS
    $bb sleep 1
done
GUEST
else
    echo 'exec ./return return' >>first/init
fi
cat >>second/init <<'GUEST'
echo RETURNED-$($bb uname -r)-SECOND
$bb poweroff -f
$bb sleep 60
GUEST
printf 'root=/dev/test rootwait rw nr_cpus=1 arm64.nomops nokaslr\n' >first/orchard/cmdline
(cd second && find . | cpio -o -H newc --owner=0:0 | gzip -1 > ../first/orchard/initrd)
if [[ -n ${guarded:-} ]]; then
    if [[ $profile != development ]]; then
        # Rebuild only the staged guard from the pinned archive. Never feed a
        # private installed recovery image or command line into the test guest.
        python3 -B - "$src/prepare-return.py" "$guarded" "$profile" <<'PY'
import gzip, runpy, sys, zipfile
from pathlib import Path
tool = runpy.run_path(sys.argv[1])
checks = tool["checks"]
with zipfile.ZipFile(sys.argv[2]) as archive:
    raw = checks["verified_bytes"](archive.read("bound/initrd"), checks["INITRD"], "initrd")
Path("test.gz").write_bytes(gzip.compress(tool["staged_pair"](raw, sys.argv[3] == "trace"), mtime=0))
PY
    else
        cp "$guarded" test.gz
        echo '8ab1dfbf704e6d3489b6535e8e335e5bb2a6b74ac6ffd402c961b66520409533  test.gz' | sha256sum -c -
    fi
    # Append just the test recovery files. Keep the production PID 1 script intact.
    (cd first/orchard && sha256sum return Image initrd cmdline > SHA256SUMS)
    (cd first && find orchard | cpio -o -H newc --owner=0:0 | gzip -1 >> ../test.gz)
    cmdline='arm64.nomops rdinit=/j72t-preinit nr_cpus=1 panic=1 nokaslr'
    if [[ $profile == trace ]]; then cmdline+=' console=tty0 fbcon=nodefer loglevel=7 j72t.usbtrace=1'; fi
    if [[ $mode != wrong-board ]]; then
        qemu-system-aarch64 -machine virt,gic-version=3,dumpdtb=virt.dtb \
            -cpu max -smp 1 -m 768 -nodefaults -display none -nic none
        fdtput -t s virt.dtb / compatible apple,j72t apple,s8003 linux,dummy-virt
        node=/reserved-memory/nvme-hmb@0
        fdtput -p -t x virt.dtb "$node" reg 0 0 0 0
        if [[ $mode == missing-disk ]]; then
            # QEMU virt RAM ends at 0x70000000. Never attach a backing disk.
            fdtput -t x virt.dtb "$node" reg 0 70000000 0 1200000
        fi
        fdtput virt.dtb "$node" no-map
        args=(-dtb virt.dtb)
    fi
else
    (cd first && find . | cpio -o -H newc --owner=0:0 | gzip -1 > ../test.gz)
fi
touch ram
limit=90
if [[ $mode == timer ]]; then limit=390; fi
SECONDS=0
timeout "$limit" qemu-system-aarch64 -machine virt,gic-version=3,memory-backend=ram \
    -object memory-backend-file,id=ram,size=768M,mem-path=ram,share=on \
    -cpu max -smp 1 -m 768 -nodefaults -display none -nic none -no-reboot \
    -kernel Image -initrd test.gz -append "$cmdline" "${args[@]}"
# No PL011 console in this kernel. Look for runtime strings generated by uname.
python3 - "$mode" "$SECONDS" "$profile" <<'PY'
import mmap, re, sys
with open("ram", "rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as ram:
    release = b"7.3.0-rc1" if sys.argv[3] != "development" else b"7.3.0-rc1-j72t-android-dev16k"
    first = (b"STARTED-" + release + b"-FIRST", b"LOADED-1-RETURN")
    if sys.argv[1] in ("wrong-board", "empty-hmb", "missing-disk"):
        first = (b"Run /j72t-preinit as init process", b"kexec_core: Starting new kernel")
    for marker in (*first, b"RETURNED-7.3.0-rc1-orchard-apple-16k-SECOND"):
        if ram.find(marker) < 0:
            raise SystemExit("Missing guest evidence for " + marker.decode())
        print("PASS", marker.decode())
    if sys.argv[1] == "missing-disk":
        if int(sys.argv[2]) < 20:
            raise SystemExit("Returned before the 20-second partition wait")
        print("PASS diskless guest elapsed seconds", sys.argv[2])
    if sys.argv[1] == "timer":
        times = [int(x[1]) for x in re.finditer(rb"WAITING-([0-9]+)-SECONDS", ram)]
        if not times or not 295 <= max(times) <= 315:
            raise SystemExit("Unexpected last guest uptime " + str(max(times, default=None)))
        print("PASS last observed guest uptime", max(times), "seconds")
PY
