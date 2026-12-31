#!/usr/bin/env bash
# Build the H4 VM audio APEX's private copy of libalsautilsv2.
set -euo pipefail
umask 077
export LC_ALL=C
[[ $# == 5 ]] || { echo "Usage: $0 AOSP AUDIO_PAYLOAD ALLOCATOR_BUILD SWIFTSHADER_BUILD NEW_OUTPUT" >&2; exit 2; }
tools=$(dirname "$(realpath -e "$0")")
payload=$(realpath -e "$2")
ad=$(realpath -e "$3/lib")
d=$(realpath -e "$4/soong/.intermediates/bionic/libc")
p=$(realpath -m "$5")
[[ -f $payload && ! -L $5 && ! -e $5 ]]
echo "a13e095271d3fe11dbcb3bac8ac4a96b6e066df87d974e8f093f7ead593ac550  $payload" | sha256sum -c -
mkdir "$p"
cd "$1"
tc=prebuilts/clang/host/linux-x86/clang-r547379
src=system/media/alsa_utils
[[ $(cd "$src"; sha256sum *.c include/*.h | sha256sum | cut -d' ' -f1) == 8f5981656f120917c5d333a3ba643172eff072a9ac67662793d62de9b0025ac3 ]]
[[ $(sha256sum external/tinyalsa_new/include/tinyalsa/*.h | sha256sum | cut -d' ' -f1) == 7d81cdd84abda08cdd6d2e43840b8b98ae5f1aa80215cd2fd2a29cb35e7a2474 ]]
cp -r "$src"/*.c "$src"/include "$p"/
cp "$tools/h4-output.inc" "$p"/
patch --batch --fuzz=0 -d "$p" -p1 < "$tools/h4-output.patch"
for l in libaudioutils libcutils libtinyalsav2 libc++ libalsautilsv2; do
    debugfs -R "cat /lib64/$l.so" "$payload" 2>>"$p/debugfs.log" >"$p/$l.so"
    test -s "$p/$l.so"
done
mv "$p/libalsautilsv2.so" "$p/original.so"
echo "53cea10cfa8db596862161c2da12beae701b762dd1302cd7589ca79c2fcf51f1  $p/original.so" | sha256sum -c -
flags=(-target aarch64-linux-android36 -O2 -flto=thin -fPIC -std=gnu11 -Wall -Werror -Wno-unused-parameter -ffunction-sections -fdata-sections -fstack-protector-strong \
    -D_FORTIFY_SOURCE=2 \
    -DANDROID \
    -D__ANDROID_VENDOR__ \
    -D__ANDROID_VNDK__ \
    -D__ANDROID_VENDOR_API__=202504 \
    -D__BIONIC_NO_PAGE_SIZE_MACRO \
    -D_FILE_OFFSET_BITS=64 \
    -D_GNU_SOURCE=1 \
    -DNDEBUG -nostdlibinc)
for inc in "$p"/include external/tinyalsa_new/include \
    system/media/audio/include \
    system/media/audio_utils/include \
    system/media/audio_effects/include \
    system/media/audio_route/include \
    system/core/libcutils/include \
    system/core/libsystem/include \
    system/core/libutils/include \
    system/logging/liblog/include \
    system/libbase/include hardware/libhardware/include \
    bionic/libc/include \
    bionic/libc/kernel/uapi/asm-arm64 \
    bionic/libc/kernel/uapi \
    bionic/libc/kernel/android/scsi \
    bionic/libc/kernel/android/uapi; do flags+=(-isystem "$inc"); done
for f in alsa_device_profile alsa_device_proxy alsa_format alsa_logging; do
    "$tc/bin/clang" "${flags[@]}" -c "$p/$f.c" -o "$p/$f.o"
done
crt() { echo "$d/$1/android_vendor_arm64_armv8-a/obj/bionic/libc/arch-common/bionic/$1.o"; }
sha256sum -c - <<SUMS
43217f3001e5252ee69661bceb1a400527e8388e67352d800b10e65c036214ce  $(crt crtbegin_so)
799806c6353469a830d6436330363b3ef7fa733093dbd3754872d6474c8a9bbd  $(crt crtend_so)
efcce90970ed85d61b9c05791ad76ff5f573035b1c0f7d2a3839063c7db5d1a0  $ad/liblog.so
93c1238107e1c3fb65c76264dc175b81fc2fbfe77a63c392e43d65ec01f3546b  $ad/libc.so
44433149f62eeb8f09f38ecd3566683fac01a0f89de6ea6d15f6e4deca1ba4bc  $ad/libm.so
9f6447d910742a57b398a6a3f31746e02302ee9547da6d02757f001058a69df3  $ad/libdl.so
SUMS
"$tc/bin/clang" -target aarch64-linux-android36 -shared -flto=thin -Wl,--no-as-needed -nostdlib -fuse-ld=lld \
    -Wl,-soname,libalsautilsv2.so,-z,defs,-z,relro,-z,now,-z,max-page-size=16384,--gc-sections,--exclude-libs,ALL,--build-id=sha1,--hash-style=gnu,--icf=safe,--pack-dyn-relocs=android+relr,-s \
    "$(crt crtbegin_so)" "$p"/{alsa_device_profile,alsa_device_proxy,alsa_format,alsa_logging}.o "$tc"/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a \
    "$p"/{libaudioutils,libcutils}.so "$ad/liblog.so" "$p"/{libtinyalsav2,libc++}.so \
    "$ad"/{libc,libm,libdl}.so "$(crt crtend_so)" -o "$p/libalsautilsv2.so"

exports() { readelf --dyn-syms -W "$1" | awk '$5~/GLOBAL|WEAK/ && $7!="UND"{print $8}' | sort; }
needed() { readelf -dW "$1" | awk '/NEEDED/{print $NF}'; }
lib="$p/libalsautilsv2.so"
diff -u <(exports "$p/original.so") <(exports "$lib")
diff -u <(needed "$p/original.so") <(needed "$lib")
readelf -lW "$lib" | awk '/LOAD/{count++;if($NF!="0x4000")exit 1}END{if(count<3)exit 1}'
echo "a58de22d6a42fedb40f58a48cbebb5350450f1ffbf8f4abecb14a9c1c15dda5d  $lib" | sha256sum -c -
