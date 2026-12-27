#!/usr/bin/env bash
# Run from a trusted directory containing this build and the compiled probe.
set -euo pipefail
[[ $# == 0 || ( $# == 1 && ( $1 == --pvr || $1 == --app-process || $1 == --staged-xrgb || $1 == --staged-xrgb-app-process ) ) ]]
sudo -n unshare --mount --propagation private --net --ipc --pid --fork --kill-child bash -se -- "$@" <<'TEST'
set -euo pipefail
umask 077
test "$(tr '\0' '\n' </proc/device-tree/compatible|head -2)" = $'apple,j72t\napple,s8003'
if [[ $# == 0 ]]; then
sha256sum -c - <<'SUMS'
b00be207923112ef891210ee88986092c7e94b3241b5084bdebfc3b30b925aac  system.img
95c5bb1c65ce729114d5a183dac1d3739d8d31cde1dc9a7349261c6f299d672f  vendor.img
SUMS
fi
test "$(findmnt -n -o FSTYPE -T /tmp)" = tmpfs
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
probe=J72tProbe
probe_sha=a0989f7e0fc3dd22e2824b0c8c85431f3ba011dd3ce567a1a93ce79a292b95b5
if [[ ${1:-} == --staged-xrgb || ${1:-} == --staged-xrgb-app-process ]]; then
    if [[ $1 == --staged-xrgb-app-process ]]; then
        probe=J72tAppProbe
        probe_sha=9449420bb1a93c5ba649dc8c9266e3c76521aeceecdc7ab1906d127d16fde398
        set -- --app-process
    fi
    pair=/j72t-android-stage-5a8935f7-b08b039a
    [[ $(realpath -e "$pair") == "$pair" && $(stat -c %u:%a "$pair") == 0:700 ]]
    [[ $(stat -c %d "$pair") == "$(stat -c %d /)" ]]
    for image in system.img vendor.img; do
        [[ -f $pair/$image && ! -L $pair/$image && $(stat -c %u:%a "$pair/$image") == 0:400 ]]
    done
    (cd "$pair" && sha256sum -c -) <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
b08b039adb67ec17082dc88ae8640cdb11ac550eb67e8cf55c7fd07880af7a31  vendor.img
SUMS
    attach "$pair/system.img" "$root"
    attach "$pair/vendor.img" "$root/vendor"
elif [[ $# == 1 ]]; then
    system=/j72t-android-stage-5a8935f7-98d32674/system.img
    test "$(stat -c %u:%a "$system")" = 0:400
    test "$(findmnt -n -o FSTYPE -T vendor.img)" = tmpfs
    head -c 100663296 vendor.img > "$dir/vendor.img"
    echo "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  $system" |sha256sum -c -
    echo "5584243cb3a261ca2e71c10063d1681e9a9adf1c645f4507d2d05697a2e3238a  $dir/vendor.img" |sha256sum -c -
    attach "$system" "$root"
    attach "$dir/vendor.img" "$root/vendor"
else
    attach system.img "$root"
    attach vendor.img "$root/vendor"
fi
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
apexes=(runtime gatekeeper keymint art i18n os.statsd tzdata adservices)
if [[ ${1:-} == --app-process ]]; then apexes+=(tethering); fi
for name in "${apexes[@]}"; do
 case $name in
 os.statsd|tzdata) src=$root/system/apex/com.android.$name.apex;apex=com.android.$name;;
 tethering) src=$root/system/apex/com.android.tethering.capex;apex=com.android.tethering;;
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
runner(){ timeout -k 2 12 setpriv --no-new-privs chroot --userspec=65534:65534 --groups=65534 "$root" /system/bin/linker64 "$@"; }


lib=/apex/com.android.runtime/lib64/bionic:/apex/com.android.art/lib64:/apex/com.android.i18n/lib64:/apex/com.android.os.statsd/lib64:/system/lib64
export ANDROID_ART_ROOT=/apex/com.android.art ANDROID_ROOT=/system ANDROID_DATA=/data ANDROID_I18N_ROOT=/apex/com.android.i18n ANDROID_TZDATA_ROOT=/apex/com.android.tzdata
mount -t tmpfs -o size=100m,nodev,nosuid,mode=0755,uid=65534,gid=65534 tmpfs "$root/data"
mkdir -p "$root/data/dalvik-cache/arm64"
chown -R 65534:65534 "$root/data/dalvik-cache"
chmod 755 "$root/data/dalvik-cache"{,/arm64}
ulimit -c 0
install -m444 J72tFramework.dex "$root/data/probe.dex"
echo "$probe_sha  $root/data/probe.dex"|sha256sum -c -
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
if [[ ${1:-} == --app-process ]]; then
# Model only the framework properties consumed by the command-line runtime.
# The property file and device nodes live solely in this test's private tmpfs.
python3 - "$root" <<'PY'
from pathlib import Path
import sys, struct
root=Path(sys.argv[1])
props={}
for part in ('system','vendor'):
    for row in (root/part/'build.prop').read_bytes().splitlines():
        if row.startswith(b'ro.') and b'=' in row:
            k,v=row.split(b'=',1)
            props[k]=v
area=bytearray(128*1024)
pos=112
nodes={}
for key in (b'ro.product.cpu.abilist64',b'ro.product.cpu.abilist',b'ro.dalvik.vm.native.bridge',*sorted(k for k,v in props.items() if k.startswith(b'ro.build.version.') and len(v)<92)):
    src=key.replace(b'ro.product.cpu.',b'ro.system.product.cpu.')
    value=props[src]
    parent=0
    for token in key.split(b'.'):
        field=parent+16
        while field in nodes:
            other,addr=nodes[field]
            if other==token: break
            field=addr+(8 if (len(token),token)<(len(other),other) else 12)
        else:
            nodes[field]=(token,pos)
            struct.pack_into('<I',area,128+field,pos)
            struct.pack_into('<I',area,128+pos,len(token))
            area[148+pos:148+pos+len(token)]=token
            pos=(pos+24+len(token))&~3
        parent=nodes[field][1]
    struct.pack_into('<I',area,132+parent,pos)
    struct.pack_into('<I92s',area,128+pos,len(value)<<24,value)
    area[224+pos:224+pos+len(key)]=key
    pos=(pos+100+len(key))&~3
struct.pack_into('<4I',area,0,pos,1,0x504f5250,0xfc6ed0ab)
path=root/'dev/__properties__'
with path.open('xb') as out: out.write(area)
path.chmod(0o444)
PY
test "$(stat -c %t:%T /dev/binder)" = a:102
grep -Eq '^ *258 binder$' /proc/misc
test -d /sys/kernel/debug/binder/proc
active=$(find /sys/kernel/debug/binder/proc -mindepth 1 -maxdepth 1 -print -quit)
[[ -z $active ]]
mknod -m 600 "$root/dev/binder" c 10 258
chown 65534:65534 "$root/dev/binder"
grep -Eq '^ *259 hwbinder$' /proc/misc
mknod -m 600 "$root/dev/hwbinder" c 10 259
chown 65534:65534 "$root/dev/hwbinder"
export BOOTCLASSPATH="$BOOTCLASSPATH:/apex/com.android.tethering/javalib/framework-connectivity.jar:/apex/com.android.tethering/javalib/framework-connectivity-t.jar"
sed -i '/^additional.namespaces/s/$/,com_android_tethering/' "$root/linkerconfig/ld.config.txt"
cat >>"$root/linkerconfig/ld.config.txt" <<'CONF'
namespace.com_android_tethering.search.paths = /apex/com.android.tethering/lib64
namespace.com_android_tethering.visible = true
namespace.com_android_tethering.isolated = true
namespace.com_android_tethering.links = default
namespace.com_android_tethering.link.default.allow_all_shared_libs = true
CONF
fi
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
vmopts=(-Xgc:CMC -Xint -Xms8m -Xmx64m -Ximage:/system/framework/boot.art)
if [[ ${1:-} == --app-process ]]; then
    export CLASSPATH=/data/probe.dex
    run=(/system/bin/app_process64 "${vmopts[@]}" /system/bin "$probe")
else
    run=(/apex/com.android.art/bin/dalvikvm64 "${vmopts[@]}" -cp /data/probe.dex J72tProbe)
fi
LD_LIBRARY_PATH="$lib" runner "${run[@]}" 2>&1 |tee "$dir/result" |tail -12
rc=${PIPESTATUS[0]}
kill "$logger" 2>/dev/null || true
wait "$logger" 2>/dev/null || true
grep -vE 'native:|DEBUG |[[:space:]]+#[0-9]' "$dir/log" |head -12|cut -c1-190
set -e
if ((rc != 0)); then exit "$rc"; fi
if [[ ${1:-} == --app-process ]]; then
    grep -Fq 'START com.android.internal.os.RuntimeInit uid 65534' "$dir/log"
    grep -Fxq 'CPU aarch64' "$dir/result"
    ! grep -Fq 'FATAL EXCEPTION' "$dir/log" || exit 1
    if [[ $probe == J72tAppProbe ]]; then
        grep -Fxq 'PASS app_process64 has Binder open during main' "$dir/result"
        grep -Fxq 'PASS local Binder Parcel exchange' "$dir/result"
        awk '
            /J72tAppProbe returning from main/ { done=1 }
            /talkWithDriver in joinThreadPool/ {
                if (!done || !/FD: -1/) bad=1
                warnings++
            }
            END {
                if (!done || bad) exit 1
                print "PASS main finished before any Binder thread exit warnings, count", warnings+0
            }
        ' "$dir/log"
    fi
fi
grep -Fxq 'PASS android.util.Base64' "$dir/result"
grep -Fxq 'PASS android.util.SparseArray' "$dir/result"
if grep -Eiq 'imageless|read barrier state mismatch' "$dir/log"; then exit 1; fi
TEST
