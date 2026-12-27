#!/usr/bin/env bash
# Compile the upstream PL061 module for the disposable virt guest only.
set -euo pipefail
umask 077
[[ $# == 4 ]] || { echo "Usage: $0 CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT" >&2; exit 2; }
candidate=$(realpath -e "$1")
old=$(realpath -e "$2")
clang=$(realpath -e "$3/prebuilts/clang/host/linux-x86/clang-r547379/bin")
[[ $(cat "$candidate/REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
src=$candidate/src
(cd "$old"; sha256sum -c - <<'HASH'
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  .config
d0ed122661f5c054abbb401f6845254ccda0bbdfbc9c24660c3fc59757faf387  Module.symvers
HASH
)
(cd "$src"; sha256sum -c - <<'HASH'
350c6c8c269e014392c14a1ef792884d6c5b4b9fa3cc1b5f0f49e47d300b685d  drivers/gpio/gpio-pl061.c
HASH
)
mkdir -- "$4"
d=$(realpath -e "$4")
mkdir "$d/build" "$d/module"
export PATH="$clang:/usr/bin:/usr/sbin:/bin"
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
cp "$old/.config" "$old/Module.symvers" "$d/build/"
make -s -C "$src" -j6 O="$d/build" modules_prepare
cmp "$old/.config" "$d/build/.config"
cp "$src/drivers/gpio/gpio-pl061.c" "$d/module/"
echo 'obj-m := gpio-pl061.o' >"$d/module/Makefile"
make -s -C "$src" -j6 O="$d/build" M="$d/module" modules
sha256sum "$d/module/gpio-pl061.ko"
