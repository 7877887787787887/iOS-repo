#!/bin/bash
# Private VM test inputs only; this is not the Android property service.
set -euo pipefail
[[ $# == 4 ]] || { echo "Usage: $0 AOSP PREPARED_MINIGBM NDK_SYSROOT OUTPUT_DIR" >&2; exit 64; }
a=$(realpath "$1"); d=$(realpath "$2"); sysroot=$(realpath "$3")
mkdir -p "$4"; out=$(realpath "$4")
here=$(cd "$(dirname "$0")" && pwd)
dir="$a/system/core/property_service"
g++ -std=c++17 -O2 -include cstring -include algorithm \
    -I"$dir/libpropertyinfoserializer/include" -I"$dir/libpropertyinfoparser/include" \
    -I"$a/system/libbase/include" "$here/pvr-test-property-info.cpp" \
    "$dir/libpropertyinfoserializer/"{property_info_serializer,trie_builder,trie_serializer}.cpp \
    "$dir/libpropertyinfoparser/property_info_parser.cpp" -o "$out/build-info"
"$out/build-info" "$out/property_info"
tc="$a/prebuilts/clang/host/linux-x86/clang-r547379"
"$tc/bin/clang" --target=aarch64-linux-android36 --sysroot="$sysroot" -O2 -Wall -Wextra -Werror \
    -c "$here/pvr-test-property-init.c" -o "$out/property-init.o"
"$tc/bin/clang" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$d/probe-crt.o" "$out/property-init.o" "$d/lib/libc.so" -o "$out/property-init"
