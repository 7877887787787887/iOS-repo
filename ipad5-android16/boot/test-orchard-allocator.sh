#!/usr/bin/env bash
# Isolate the packaged Android allocator on the J72t under Omarchy. No Binder access.
sudo -n unshare --mount --propagation private --net --ipc --pid --fork --kill-child bash -se <<'TEST'
set -euo pipefail
umask 077
ulimit -c 0
test "$(findmnt -n -o FSTYPE -T /tmp)" = tmpfs
cd /j72t-android-stage-5a8935f7-1a98dccd
test "$(stat -c '%u:%a' .)" = 0:700
test "$(tr '\0' '\n' </proc/device-tree/compatible|head -2)" = $'apple,j72t\napple,s8003'
for image in system.img vendor.img; do
 [[ -f $image && ! -L $image && $(stat -c '%u:%a' "$image") == 0:400 ]]
done
[[ $(basename "$(readlink -f /sys/class/drm/card1/device/driver)") == apple-adbe ]]
[[ $(basename "$(readlink -f /sys/class/drm/renderD128/device/driver)") == powervr ]]
sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d  vendor.img
SUMS
dir=$(mktemp -d /tmp/j72t-real.XXXXXXXX)
root=$dir/root
mkdir "$root"
devs=()
cleanup(){
 cd /
 if mountpoint -q "$root";then umount -R "$root";fi
 for ((i=${#devs[@]}-1;i>=0;i--));do losetup -d "${devs[i]}";done
 if [[ "$dir" =~ ^/tmp/j72t-real\.[a-zA-Z0-9]{8}$ ]];then rm -rf --one-file-system "$dir";fi
}
trap cleanup EXIT
attach(){
 local dev
 dev=$(losetup --read-only --find --show "$1")
 devs+=("$dev")
 test "$(blockdev --getro "$dev")" = 1
 mount -t ext4 -o ro,noload,nodev,nosuid "$dev" "$2"
 findmnt -n -o SOURCE,FSTYPE,OPTIONS "$2"
}
attach system.img "$root"
attach vendor.img "$root/vendor"
mount -t tmpfs -o size=2m,nodev,nosuid tmpfs "$root/apex"
mount -t proc -o nosuid,nodev,noexec,ro proc "$root/proc"
mount -t tmpfs -o size=1m,nosuid,noexec tmpfs "$root/dev"
for node in null zero random urandom;do touch "$root/dev/$node";mount --bind "/dev/$node" "$root/dev/$node";done
src=$root/system/apex/com.android.runtime.apex
apex=com.android.runtime
 python3 - "$src" "$dir/runtime.img" <<'PY'
import sys,zipfile,shutil,io
z=zipfile.ZipFile(sys.argv[1])
if "original_apex" in z.namelist():z=zipfile.ZipFile(io.BytesIO(z.read("original_apex")))
with  z.open("apex_payload.img") as src,open(sys.argv[2],"xb") as dest:shutil.copyfileobj(src,dest)
PY
 mkdir "$root/apex/$apex"
 attach "$dir/runtime.img" "$root/apex/$apex"
lib=/apex/com.android.runtime/lib64/bionic:/vendor/lib64:/system/lib64
service=/vendor/bin/hw/android.hardware.graphics.allocator-service.minigbm
mkdir -p "$root/dev/socket" "$root/dev/dri"
chmod 755 "$root/dev" "$root/dev/socket" "$root/dev/dri" "$root/apex"
test ! -e "$root/dev/binder"
test ! -e "$root/dev/vndbinder"
for phase in control render display physical; do
 case "$phase" in
   control) nodes=() ;;
   render) nodes=(renderD128) ;;
   display) nodes=(card1) ;;
   physical) nodes=(card0 card1 renderD128) ;;
 esac
 for name in "${nodes[@]}"; do
     test -c "/dev/dri/$name"
     touch "$root/dev/dri/$name"
     mount --bind "/dev/dri/$name" "$root/dev/dri/$name"
 done
python3 -u - "$root/dev/socket/logdw" <<'PY' >"$dir/log" &
import socket,os,sys
s=socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM)
s.bind(sys.argv[1])
os.chmod(sys.argv[1],0o666)
s.settimeout(12)
try:
 while True:
  data=s.recv(5000)
  print(data[12:].decode('utf8','replace').replace(chr(0),' ')[:350])
except TimeoutError:pass
PY
logger=$!
sleep 0.2
set +e
{ LD_LIBRARY_PATH="$lib" timeout -k 1 5 setpriv --no-new-privs chroot --userspec=65534:65534 --groups="$(stat -c %g /dev/dri/card1),$(stat -c %g /dev/dri/renderD128)" "$root" /system/bin/linker64 "$service" >"$dir/result" 2>&1; } 2>"$dir/status"
rc=$?
sleep 0.1
kill "$logger" 2>/dev/null || true
wait "$logger" 2>/dev/null || true
set -e
unlink "$root/dev/socket/logdw"
for name in "${nodes[@]}";do
 umount "$root/dev/dri/$name"
 unlink "$root/dev/dri/$name"
done
echo "$phase status=$rc"
grep -E "starting up|Failed to initialize|Binder driver" "$dir/log" |cut -c1-170 || :
grep -Fq 'Minigbm AIDL allocator starting up' "$dir/log"
case $phase in
 control|render)
   test "$rc" = 1
   grep -Fq 'Failed to initialize Minigbm AIDL allocator' "$dir/log" ;;
 display|physical)
   test "$rc" = 134
   grep -Fq "Binder driver '/dev/binder' could not be opened" "$dir/log"
   if grep -Fq 'Failed to initialize' "$dir/log";then exit 1;fi ;;
esac
done
echo "PASS driver initialization reached Binder only with ADBE. Binder was deliberately absent."
TEST
