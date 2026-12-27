#!/usr/bin/env bash
# Cross-build a driver-only check against the exact Android 16 libraries.
set -euo pipefail
umask 077
here=$(dirname "$(realpath "$0")")
aosp=$(realpath "${1:?AOSP checkout}")
pair=$(realpath "${2:?verified combined image directory}")
out=$(realpath -m "${3:?new output file}")
[[ ! -e $out && ! -L $out ]]
(cd "$pair"; sha256sum -c - <<'SUMS'
5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  system.img
1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d  vendor.img
SUMS
)
tmp=$(mktemp -d)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
debugfs -R 'dump /system/apex/com.android.runtime.apex runtime.apex' "$pair/system.img"
python3 - <<'PY'
import zipfile
with zipfile.ZipFile("runtime.apex") as z:
    z.extract("apex_payload.img")
PY
debugfs -R 'dump /lib64/bionic/libc.so libc.so' apex_payload.img
debugfs -R 'dump /lib64/libc++.so libc++.so' "$pair/vendor.img"
debugfs -R 'dump /lib64/libminigbm_gralloc.so gralloc.so' "$pair/vendor.img"
cd "$aosp"
bin=prebuilts/clang/host/linux-x86/clang-r547379
crt=bionic/libc/arch-common/bionic
flags=(-target aarch64-linux-android36 -fPIE -O2 -nostdinc++ -nostdlibinc -D__BIONIC_NO_PAGE_SIZE_MACRO
    -isystem bionic/libc/include -isystem bionic/libc/kernel/uapi/asm-arm64
    -isystem bionic/libc/kernel/uapi -isystem bionic/libc/kernel/android/scsi -isystem bionic/libc/kernel/android/uapi)
"$bin/bin/clang" "${flags[@]}" -fno-stack-protector -c "$crt/crtbegin.c" -o "$tmp/crt.o"
"$bin/bin/clang++" -isystem "$bin/include/c++/v1" "${flags[@]}" -std=c++20 -mno-outline-atomics -fno-exceptions -fno-rtti \
    -c "$here/allocator-init.cpp" -o "$tmp/probe.o"
"$bin/bin/clang" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$tmp"/{crt.o,probe.o,gralloc.so,libc++.so,libc.so} -o "$tmp/probe"
readelf -d "$tmp/probe" |grep NEEDED
echo "697884b56951755b9fb5ff7047b43392a1d979369a3f926b2e79a0130624e78c  $tmp/probe" |sha256sum -c -
if [[ ${J72T_TEST_NO_DRIVER:-0} == 1 ]]; then
    # Hide host DRM devices only inside the disposable test namespace.
    cd "$tmp"
    mkdir system vendor runtime
    debugfs -R 'rdump /system/lib64 system' "$pair/system.img" 2>system.log
    debugfs -R 'rdump /lib64 vendor' "$pair/vendor.img" 2>vendor.log
    debugfs -R 'rdump /lib64 runtime' apex_payload.img 2>runtime.log
    debugfs -R 'dump /bin/linker64 linker64' apex_payload.img
    chmod 700 linker64
    ulimit -c 0
    status=0
    timeout 12 unshare -Ur -m --propagation private bash -ec '
        if [[ -d /dev/dri ]]; then mount -t tmpfs -o nodev,nosuid,noexec tmpfs /dev/dri; fi
        exec qemu-aarch64 -E LD_LIBRARY_PATH="$PWD/runtime/lib64/bionic:$PWD/vendor/lib64:$PWD/system/lib64" \
            ./linker64 "$PWD/probe"
    ' >result || status=$?
    [[ $status == 1 ]]
    grep -Fx NO_DRIVER result
fi
install -m 700 "$tmp/probe" "$out"
sha256sum "$out"
