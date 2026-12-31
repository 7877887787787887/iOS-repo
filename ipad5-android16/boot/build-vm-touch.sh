#!/usr/bin/env bash
# Compile the input, power, CPU policy, event observer or PCM module for the disposable virt guest only.
set -euo pipefail
umask 077
counters=0
repeat=0
pattern=0
stream=0
dma=0
timing=0
active=0
sync_pcm=0
if [[ $# == 5 && $5 == --pcm-sync ]]; then
    sync_pcm=1
    set -- "$1" "$2" "$3" "$4" --pcm-active
fi
if [[ $# == 5 && $5 == --pcm-active ]]; then
    active=1
    set -- "$1" "$2" "$3" "$4" --pcm-timing
fi
if [[ $# == 5 && $5 == --pcm-timing ]]; then
    timing=1
    set -- "$1" "$2" "$3" "$4" --pcm-dma
fi
if [[ $# == 5 && $5 == --pcm-dma ]]; then
    dma=1
    set -- "$1" "$2" "$3" "$4" --pcm-stream
fi
if [[ $# == 5 && $5 == --pcm-stream ]]; then
    stream=1
    set -- "$1" "$2" "$3" "$4" --pcm-pattern
fi
if [[ $# == 5 && ( $5 == --pcm-counters || $5 == --pcm-repeat || $5 == --pcm-pattern ) ]]; then
    if [[ $5 == --pcm-repeat || $5 == --pcm-pattern ]]; then repeat=1; fi
    if [[ $5 == --pcm-pattern ]]; then pattern=1; fi
    counters=1
    set -- "$1" "$2" "$3" "$4" --pcm
fi
[[ $# == 4 || ($# == 5 && ( $5 == --power || $5 == --power-lights || $5 == --display-cycle || $5 == --freq || $5 == --event || $5 == --pcm )) || ($# == 6 && ( $5 == --classic || $5 == --classic-timing || $5 == --pinch )) ]] || { echo "Usage: $0 CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT [--power | --power-lights | --display-cycle | --freq | --event | --pcm | --pcm-counters | --pcm-repeat | --pcm-pattern | --pcm-stream | --pcm-dma | --pcm-timing | --pcm-active | --pcm-sync | --classic|--classic-timing|--pinch TOUCH_BUILD]" >&2; exit 2; }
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
if [[ $# == 5 && $5 == --freq ]]; then module=j72t-vm-freq; fi
if [[ $# == 5 && $5 == --event ]]; then module=j72t-vm-event; fi
if [[ $# == 5 && $5 == --pcm ]]; then module=j72t-vm-pcm; fi
cp "$(dirname "$0")/$module.c" "$d/module/"
if [[ $module == j72t-vm-pcm ]]; then
    cp "$(dirname "$0")/H4PcmProbe.java" "$d/module/"
    if [[ $counters == 1 ]]; then
        patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-counters.patch"
        if [[ $repeat == 1 ]]; then
            patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-repeat.patch"
        fi
        if [[ $pattern == 1 ]]; then
            patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-pattern.patch"
        fi
        if [[ $stream == 1 ]]; then
            patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-stream.patch"
            if [[ $dma == 1 ]]; then
                patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-dma.patch"
                if [[ $timing == 1 ]]; then
                    patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-timing.patch"
                    if [[ $sync_pcm == 1 ]]; then
                        patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-sync.patch"
                    fi
                fi
            fi
        fi
    fi
fi
echo "obj-m := $module.o" >"$d/module/Makefile"
if [[ $module == j72t-vm-power && $5 != --power ]]; then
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
    if [[ $5 == --classic-timing ]]; then
        patch -d "$d/module" -p1 --batch --fuzz=0 < "$here/h4-classic-timing.patch"
    fi
    if [[ $5 == --pinch ]]; then
        echo 'ccflags-y += -DJ72T_VM_PINCH' >>"$d/module/Makefile"
    fi
fi
make -s -C "$src" -j6 O="$d/build" M="$d/module" modules
sha256sum "$d/module/$module.ko"
if [[ $module == j72t-vm-pcm ]]; then
    if [[ $active == 1 ]]; then
        patch -d "$d/module" -p1 --batch --fuzz=0 < "$(dirname "$0")/h4-pcm-active.patch"
    fi
    pre=$(realpath -e "$3/prebuilts")
    jdk=$pre/jdk/jdk21/linux-x86/bin
    sdk=$pre/sdk/36/public/android.jar
    mkdir "$d/probe"
    "$jdk/javac" -Xlint:-options -g:none -source 8 -target 8 -bootclasspath "$sdk" \
        -d "$d/probe" "$d/module/H4PcmProbe.java"
    "$jdk/java" -cp "$pre/r8/r8.jar" com.android.tools.r8.D8 --release --min-api 36 \
        --lib "$sdk" --output "$d/probe" "$d/probe/H4PcmProbe.class"
    cp "$d/probe/classes.dex" "$d/module/h4-pcm.dex"
    sha256sum "$d/module/h4-pcm.dex"
fi
