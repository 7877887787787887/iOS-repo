#!/usr/bin/env bash
# Compile the input or power module for the disposable virt guest only.
set -euo pipefail
umask 077
[[ $# == 4 || ($# == 5 && ( $5 == --power || $5 == --power-lights || $5 == --display-cycle )) || ($# == 6 && ( $5 == --classic || $5 == --pinch )) ]] || { echo "Usage: $0 CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT [--power | --power-lights | --display-cycle | --classic|--pinch TOUCH_BUILD]" >&2; exit 2; }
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
mkdir -- "$4"
d=$(realpath -e "$4")
mkdir "$d/build" "$d/module"
export PATH="$clang:/usr/bin:/usr/sbin:/bin"
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
cp "$old/.config" "$old/Module.symvers" "$d/build/"
make -s -C "$src" -j6 O="$d/build" modules_prepare
cmp "$old/.config" "$d/build/.config"
module=j72t-vm-touch
if [[ $# == 5 ]]; then module=j72t-vm-power; fi
cp "$(dirname "$0")/$module.c" "$d/module/"
echo "obj-m := $module.o" >"$d/module/Makefile"
if [[ $# == 5 && $5 != --power ]]; then
    cp "$(dirname "$0")/j72t-vm-lights.inc" "$d/module/"
    echo 'ccflags-y += -DJ72T_VM_LIGHTS' >>"$d/module/Makefile"
fi
if [[ $# == 5 && $5 == --display-cycle ]]; then
    echo 'ccflags-y += -DJ72T_VM_DISPLAY_CYCLE' >>"$d/module/Makefile"
fi
if [[ $# == 6 ]]; then
    here=$(dirname "$(realpath "$0")")
    cp "$here/j72t-vm-classic.inc" "$d/module/"
    python3 -IB "$here/extract-vm-classic.py" "$6/module/apple_z2.c" "$d/module/classic-decoder.inc"
    echo 'ccflags-y += -DJ72T_VM_CLASSIC' >>"$d/module/Makefile"
    if [[ $5 == --pinch ]]; then
        echo 'ccflags-y += -DJ72T_VM_PINCH' >>"$d/module/Makefile"
    fi
fi
make -s -C "$src" -j6 O="$d/build" M="$d/module" modules
sha256sum "$d/module/$module.ko"
