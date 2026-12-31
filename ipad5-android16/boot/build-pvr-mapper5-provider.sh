#!/bin/bash
# Isolated experiment. This direct-lookup provider is not for installation.
set -euo pipefail
[[ $# == 4 ]] || { echo "Usage: $0 AOSP NDK_SYSROOT MESA_SOURCE OUTPUT_DIR" >&2; exit 64; }
a=$(realpath "$1"); sysroot=$(realpath "$2"); mesa=$(realpath "$3")
mkdir -p "$4"; out=$(realpath "$4")
here=$(cd "$(dirname "$0")" && pwd)
tc="$a/prebuilts/clang/host/linux-x86/clang-r547379"
"$tc/bin/clang++" --target=aarch64-linux-android35 --sysroot="$sysroot" \
    -std=gnu++17 -fPIC -fno-exceptions -fno-rtti -fvisibility=hidden -Wall -Wextra -Werror \
    -I"$here" -I"$mesa/include/android_stub" \
    -I"$a/hardware/interfaces/graphics/mapper/stable-c/include" \
    -c "$here/pvr-mapper5-provider.cpp" -o "$out/provider.o"
"$tc/bin/clang++" --target=aarch64-linux-android35 --sysroot="$sysroot" \
    -nostdlib++ -shared -Wl,-z,max-page-size=16384,-z,relro,-z,now,--no-undefined,-soname,libj72t_mapper5.so \
    "$out/provider.o" -ldl -o "$out/libj72t_mapper5.so"
