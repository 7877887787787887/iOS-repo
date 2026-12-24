#!/usr/bin/env bash
# Run from a trusted directory containing this build and the compiled probe.
sudo -n unshare --mount --propagation private --net --ipc --pid --fork --kill-child bash -se <<'TEST'
set -euo pipefail
umask 077
test "$(tr '\0' '\n' </proc/device-tree/compatible|head -2)" = $'apple,j72t\napple,s8003'
sha256sum -c - <<'SUMS'
b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac  system.img
95c5bb1c65ce729114d5a183dac1d3739d8d31cde1dc9a7349261c6f299d672f  vendor.img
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
for item in system/bin/init system/bin/app_process64 system/bin/servicemanager system/etc/init/hw/init.zygote64.rc vendor/etc/selinux/precompiled_sepolicy;do test -s "$root/$item";done
for part in plat product system_ext; do
 sub=$part
 if [ "$part" = plat ];then sub=system;else sub=system/$part;fi
 cmp "$root/$sub/etc/selinux/${part}_sepolicy_and_mapping.sha256" "$root/vendor/etc/selinux/precompiled_sepolicy.${part}_sepolicy_and_mapping.sha256"
 echo "Matched $part SELinux mapping"
done
find "$root/system" -name SystemUI.apk -o -name Launcher3QuickStep.apk -o -name Settings.apk
mount -t tmpfs -o size=2m,nodev,nosuid tmpfs "$root/apex"
mount -t proc -o nosuid,nodev,noexec,ro proc "$root/proc"
mount -t tmpfs -o size=1m,nosuid,noexec tmpfs "$root/dev"
for node in null zero random urandom;do touch "$root/dev/$node";mount --bind "/dev/$node" "$root/dev/$node";done
for name in runtime gatekeeper keymint art i18n os.statsd tzdata adservices; do
 case $name in
 os.statsd|tzdata) src=$root/system/apex/com.android.$name.apex;apex=com.android.$name;;
 adservices) src=$root/system/apex/com.android.adservices.capex;apex=com.android.adservices;;
 art) src=$root/system/apex/com.android.art.capex;apex=com.android.art;;
 i18n) src=$root/system/apex/com.android.i18n.apex;apex=com.android.i18n;;
 runtime) src=$root/system/apex/com.android.runtime.apex; apex=com.android.runtime;;
 gatekeeper) src=$root/vendor/apex/com.android.hardware.gatekeeper.nonsecure.apex;apex=com.android.hardware.gatekeeper;;
 keymint) src=$root/vendor/apex/com.android.hardware.keymint.rust_nonsecure.apex;apex=com.android.hardware.keymint;;
 esac
 python3 - "$src" "$dir/$name.img" <<'PY'
import sys,zipfile,shutil,io
z=zipfile.ZipFile(sys.argv[1])
if "original_apex" in z.namelist():z=zipfile.ZipFile(io.BytesIO(z.read("original_apex")))
with  z.open("apex_payload.img") as src,open(sys.argv[2],"xb") as dest:shutil.copyfileobj(src,dest)
PY
 mkdir "$root/apex/$apex"
 attach "$dir/$name.img" "$root/apex/$apex"
done
runner(){ timeout 10 setpriv --no-new-privs chroot --userspec=65534:65534 --groups=65534 "$root" /system/bin/linker64 "$@"; }


lib=/apex/com.android.runtime/lib64/bionic:/apex/com.android.art/lib64:/apex/com.android.i18n/lib64:/apex/com.android.os.statsd/lib64:/system/lib64
export ANDROID_ART_ROOT=/apex/com.android.art ANDROID_ROOT=/system ANDROID_DATA=/data ANDROID_I18N_ROOT=/apex/com.android.i18n ANDROID_TZDATA_ROOT=/apex/com.android.tzdata
mount -t tmpfs -o size=100m,nodev,nosuid,mode=0755,uid=65534,gid=65534 tmpfs "$root/data"
mkdir -p "$root/data/dalvik-cache/arm64"
chown -R 65534:65534 "$root/data/dalvik-cache"
chmod 755 "$root/data/dalvik-cache"{,/arm64}
ulimit -c 0
echo "a0989f7e0fc3dd22e2824b0c8c85431f3ba011dd3ce567a1a93ce79a292b95b5  J72tFramework.dex"|sha256sum -c -
install -m444 J72tFramework.dex "$root/data/probe.dex"
export BOOTCLASSPATH=/apex/com.android.art/javalib/core-oj.jar:/apex/com.android.art/javalib/core-libart.jar:/apex/com.android.art/javalib/okhttp.jar:/apex/com.android.art/javalib/bouncycastle.jar:/apex/com.android.art/javalib/apache-xml.jar:/system/framework/framework.jar:/system/framework/framework-graphics.jar:/system/framework/framework-location.jar:/system/framework/ext.jar:/system/framework/telephony-common.jar:/system/framework/voip-common.jar:/system/framework/ims-common.jar:/system/framework/framework-ondeviceintelligence-platform.jar:/apex/com.android.i18n/javalib/core-icu4j.jar
export DEX2OATBOOTCLASSPATH="$BOOTCLASSPATH"
export BOOTCLASSPATH="$BOOTCLASSPATH:/apex/com.android.adservices/javalib/framework-adservices.jar"
mount -t tmpfs -o size=1m,nodev,nosuid,noexec,mode=0755 tmpfs "$root/linkerconfig"
cat > "$root/linkerconfig/ld.config.txt" <<CONF
dir.art = /apex/com.android.art/bin/
dir.art = /system/bin/
[art]
additional.namespaces = com_android_art,com_android_i18n,com_android_adservices
namespace.com_android_art.visible = true
namespace.com_android_art.isolated = true
namespace.com_android_art.links = default
namespace.com_android_art.link.default.allow_all_shared_libs = true
namespace.com_android_i18n.visible = true
namespace.com_android_i18n.isolated = true
namespace.com_android_i18n.links = default
namespace.com_android_i18n.link.default.allow_all_shared_libs = true
namespace.com_android_adservices.visible = true
namespace.com_android_adservices.isolated = true
namespace.com_android_adservices.links = default
namespace.com_android_adservices.link.default.allow_all_shared_libs = true
namespace.default.visible = true
namespace.default.isolated = true
namespace.default.search.paths = $lib
namespace.default.permitted.paths = /system:/apex
CONF
chmod 644 "$root/linkerconfig/ld.config.txt"
runner /system/bin/toybox uname -m
# --all derives this directory from modules.load. Use -D with explicit
# names to query the same dependency graph without inserting any module.
mapfile -t modules < "$root/vendor/lib/modules/modules.load"
test "${#modules[@]}" -eq 15
LD_LIBRARY_PATH="/vendor/lib64:$lib" runner /vendor/bin/modprobe -D -b -d /vendor/lib/modules "${modules[@]}" > "$dir/modules" 2>&1 || { tail -12 "$dir/modules"; exit 1; }
for module in "${modules[@]}"; do
    grep -Fxq "Dependencies for $module:" "$dir/modules"
    grep -Fxq "/vendor/lib/modules/$module" "$dir/modules"
done
grep '^/vendor/lib/modules/' "$dir/modules" | sort -u > "$dir/paths"
while read -r path; do test -s "$root$path"; done < "$dir/paths"
echo "PASS Android modprobe dry run for ${#modules[@]} drivers, $(wc -l < "$dir/paths") unique module files"
export ANDROID_LOG_TAGS='*:i'
mkdir -p "$root/dev/socket"
chmod 755 "$root/dev" "$root/dev/socket" "$root/apex" "$root/data"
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
LD_LIBRARY_PATH="$lib" runner /apex/com.android.art/bin/dalvikvm64 -Xgc:CMC -Xint -Xms8m -Xmx64m -Ximage:/system/framework/boot.art -cp /data/probe.dex J72tProbe 2>&1 |tee "$dir/result" |tail -12
rc=${PIPESTATUS[0]}
kill "$logger" 2>/dev/null || true
wait "$logger" 2>/dev/null || true
grep -vE 'native:|DEBUG |[[:space:]]+#[0-9]' "$dir/log" |head -12|cut -c1-190
set -e
if ((rc != 0)); then exit "$rc"; fi
grep -Fxq 'PASS android.util.Base64' "$dir/result"
grep -Fxq 'PASS android.util.SparseArray' "$dir/result"
if grep -Eiq 'imageless|read barrier state mismatch' "$dir/log"; then exit 1; fi
TEST
