#!/usr/bin/env bash
# Compile the DART object in isolation. No device tree or boot partition writes.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Expected CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT" >&2; exit 2; }
src=$(realpath -e "$1")/src
saved=$(realpath -e "$2")
aosp=$(realpath -e "$3")
out=$(realpath -m "$4")
here=$(dirname "$(realpath "$0")")
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
check_inputs() {
    sha256sum -c - <<HASH
d8e800077a313ccac29f5d9c5cc3cd336e19a66335f38f717f0d394fbbbbaa2a  $src/drivers/iommu/apple-dart.c
cdf7efdad582133104dfe6253ba15ad1d8e80c1697e7ce0c560640b30a64e839  $src/include/linux/apple-ans.h
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  $saved/.config
HASH
}
check_inputs
mkdir "$out"
cp "$saved/.config" "$out/.config"
cp "$src/include/linux/apple-ans.h" "$out/apple-ans.h"
sed -i '/^struct device;$/a int apple_ans_dart_stop(struct device *dev);' "$out/apple-ans.h"
cat "$src/drivers/iommu/apple-dart.c" >"$out/apple-dart.c"
printf '\n#include <linux/kexec.h>\n#include <linux/apple-ans.h>\n' >>"$out/apple-dart.c"
cat "$here/j72t-ans-dart.inc" >>"$out/apple-dart.c"
export src out
unshare -Ur -m bash -se <<'BUILD'
mount --make-rprivate /
mount --bind "$out/apple-ans.h" "$src/include/linux/apple-ans.h"
mount --bind "$out/apple-dart.c" "$src/drivers/iommu/apple-dart.c"
make -s -C "$src" O="$out" olddefconfig
make -s -C "$src" O="$out" -j8 drivers/iommu/apple-dart.o
BUILD
check_inputs
cmp "$saved/.config" "$out/.config"
object="$out/drivers/iommu/apple-dart.o"
llvm-nm "$object" | grep ' T apple_ans_dart_stop$'
llvm-readelf -h "$object" | grep 'Machine:.*AArch64'
sha256sum "$object"
