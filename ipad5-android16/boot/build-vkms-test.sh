#!/usr/bin/env bash
# External virtual display for QEMU only. Leave the native kernel and vendor untouched.
set -euo pipefail
umask 077
base=$(realpath "${1:?Android workspace containing aosp and native-e136b3f}")
saved=$(realpath "${2:?saved development kernel directory}")
dest=$(realpath -m "${3:?new directory for vkms.ko}")
[[ ! -e $dest && ! -L $dest ]]
src="$base/native-e136b3f/candidate/src"
[[ $(cat "$base/native-e136b3f/candidate/REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
(cd "$saved"; sha256sum -c - <<'CHECK'
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  .config
d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387  Module.symvers
e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8  Image.gz
CHECK
)
export LOCALVERSION=-j72t-android-dev16k ARCH=arm64 LLVM=1
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:$PATH"
out=$(mktemp -d)
trap 'rm -rf -- "$out"' EXIT
cp "$saved/.config" "$out/"
make -s -C "$src" O="$out" -j6 olddefconfig modules_prepare
cmp "$saved/.config" "$out/.config"
cp "$saved/Module.symvers" "$out/"
cp -a "$src/drivers/gpu/drm/vkms" "$out/vkms"
make -s -C "$src" O="$out" M="$out/vkms" CONFIG_DRM_VKMS=m -j6 modules
mkdir "$dest"
install -m 600 "$out/vkms/vkms.ko" "$dest/vkms.ko"
sha256sum "$dest/vkms.ko"
