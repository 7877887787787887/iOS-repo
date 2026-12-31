#!/usr/bin/env bash
# Build the H4 VM audio APEX's private copy of libnbaio_mono.
set -euo pipefail
umask 077
export LC_ALL=C
clock=0
case ${1:-} in
    --clocked) clock=1; shift ;;
    --resume) clock=2; shift ;;
    --steady) clock=3; shift ;;
    --reprime) clock=4; shift ;;
esac
[[ $# == 5 ]] || { echo "Usage: $0 [--clocked|--resume|--steady|--reprime] AOSP AUDIO_PAYLOAD ALLOCATOR_BUILD SWIFTSHADER_BUILD NEW_OUTPUT" >&2; exit 2; }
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
src=frameworks/av/media/libnbaio
(cd "$src"; sha256sum -c - <<'SUMS'
540e90b2fdedf76d6178529eca1db8c9f3703d1709c63ad88c721f36927daf7e  MonoPipe.cpp
3060fe0fb443609e8452149b9bb077a562282728fdb3fad04d5a6077c0981bdc  MonoPipeReader.cpp
55243afaaa04afbfb5090325d80f50812f80dc2e7308fc719d9be4d6a7f5553f  NBAIO.cpp
SUMS
)
for l in libaudioutils libcutils libutils libc++ libnbaio_mono; do
    debugfs -R "cat /lib64/$l.so" "$payload" 2>>"$p/debugfs.log" >"$p/$l.so"
    test -s "$p/$l.so"
done
mv "$p/libnbaio_mono.so" "$p/original.so"
cp "$src"/{MonoPipe,MonoPipeReader,NBAIO}.cpp "$p/"
patch --batch --fuzz=0 -d "$p" -p1 < "$tools/h4-monopipe.patch"
if [[ $clock != 0 ]]; then
    patch --batch --fuzz=0 -d "$p" -p1 < "$tools/h4-monopipe-clock.patch"
fi
if [[ $clock -ge 2 ]]; then
    patch --batch --fuzz=0 -d "$p" -p1 < "$tools/h4-monopipe-resume.patch"
fi
if [[ $clock -ge 3 ]]; then
    patch --batch --fuzz=0 -d "$p" -p1 < "$tools/h4-monopipe-steady.patch"
fi
if [[ $clock == 4 ]]; then
    patch --batch --fuzz=0 -d "$p" -p1 < "$tools/h4-monopipe-reprime.patch"
fi
flags=(-target aarch64-linux-android36 -O2 -flto=thin -fsanitize=cfi -fsanitize-cfi-cross-dso -fsanitize-trap=cfi -fvisibility=default -fno-sanitize-link-runtime -fPIC -fno-rtti -fno-exceptions -std=gnu++20 -fvisibility-inlines-hidden -ffunction-sections -fdata-sections -fstack-protector-strong \
    -D_FORTIFY_SOURCE=2 \
    -DANDROID \
    -D__ANDROID_VENDOR__ \
    -D__ANDROID_VNDK__ \
    -D__ANDROID_VENDOR_API__=202504 \
    -D__BIONIC_NO_PAGE_SIZE_MACRO \
    -D_FILE_OFFSET_BITS=64 \
    -D_GNU_SOURCE=1 \
    -DNDEBUG -nostdlibinc -nostdinc++ -Wno-invalid-offsetof)
for inc in "$tc"/android_libc++/platform/aarch64/include/c++/v1 "$tc"/include/c++/v1 "$src"/include_mono frameworks/av/media/libaudioclient/include \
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
for f in NBAIO MonoPipe MonoPipeReader; do
    "$tc/bin/clang++" "${flags[@]}" -c "$p/$f.cpp" -o "$p/$f.o"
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
"$tc/bin/clang++" -target aarch64-linux-android36 -shared -flto=thin -fsanitize=cfi -fsanitize-cfi-cross-dso -fsanitize-trap=cfi -fno-sanitize-link-runtime -nostdlib -fuse-ld=lld \
    -Wl,-soname,libnbaio_mono.so,-z,defs,-z,relro,-z,now,-z,max-page-size=16384,--gc-sections,--exclude-libs,ALL,--build-id=sha1,--hash-style=gnu,--icf=safe,--pack-dyn-relocs=android+relr,-s \
    "$(crt crtbegin_so)" "$p"/{MonoPipe,MonoPipeReader,NBAIO}.o "$tc"/lib/clang/20/lib/linux/libclang_rt.builtins-aarch64-android.a \
    "$p"/{libaudioutils,libcutils}.so "$ad/liblog.so" "$p"/{libutils,libc++}.so \
    "$ad"/{libc,libm,libdl}.so "$(crt crtend_so)" -o "$p/libnbaio_mono.so"

exports() { readelf --dyn-syms -W "$1" | awk '$5~/GLOBAL|WEAK/ && $7!="UND"{print $8}' | sort; }
needed() { readelf -dW "$1" | awk '/NEEDED/{print $NF}'; }
lib="$p/libnbaio_mono.so"
diff -u <(exports "$p/original.so") <(exports "$lib")
diff -u <(needed "$p/original.so") <(needed "$lib")
exports "$lib" | grep -Fx __cfi_check
readelf -lW "$lib" | awk '/LOAD/{count++;if($NF!="0x4000")exit 1}END{if(count<3)exit 1}'
pin=ef39865cb7d7463137a0f065158499fb2cd83090a2330874d8e88b52a91f0d5e
if [[ $clock == 1 ]]; then pin=3837e29ff273bd5ac46398f5f7d88ff8cacd3ab4a2cca5a74de95352e786c1a3; fi
if [[ $clock == 2 ]]; then pin=2172acc8decc95ae15a8d94c9ccf020055f00764b2505dc9627d04b9a450930a; fi
if [[ $clock == 3 ]]; then pin=6212020489a871fe110ac65bb1ad1b848889c384e48978cbc742dd76c9911cb3; fi
if [[ $clock == 4 ]]; then pin=2af776ac806a84cdeaffdf58babae6ca1434aba10ead0ee7ec056702843192a8; fi
echo "$pin  $lib" | sha256sum -c -
