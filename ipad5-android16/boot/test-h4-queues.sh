#!/usr/bin/env bash
# Usage from AOSP root: bash test-h4-queues.sh WORK RUNTIME ORIGINAL_HAL [TWO_QUEUE_HAL [--all-queues]]
set -euo pipefail
umask 077
ulimit -c 0
[[ $# == 3 || $# == 4 || ( $# == 5 && $5 == --all-queues ) ]] || exit 2
src=$(dirname "$(realpath "$0")")
work=$(realpath -e "$1")
rt=$(realpath -e "$2")
old=$(realpath -e "$3")
echo "6a29cffd058ebfdf16245a0d73d66eba12cafe0652b70f64ed70d88420e4f580  $old" |sha256sum -c -
cc=prebuilts/clang/host/linux-x86/clang-r547379/bin/clang
lib="$rt/runtime/lib64/bionic"
flags=(-target aarch64-linux-android36 -fPIE -O2 -nostdinc++ -nostdlibinc -D__BIONIC_NO_PAGE_SIZE_MACRO
    -isystem bionic/libc/include -isystem bionic/libc/kernel/uapi/asm-arm64
    -isystem bionic/libc/kernel/uapi -isystem bionic/libc/kernel/android/scsi -isystem bionic/libc/kernel/android/uapi)
"$cc" "${flags[@]}" -fno-stack-protector -c bionic/libc/arch-common/bionic/crtbegin.c -o "$work/queue-crt.o"
case ${J72T_BLIT:-0} in
    0) ;;
    1) flags+=(-DJ72T_BLIT) ;;
    reverse) flags+=(-DJ72T_BLIT -DJ72T_BLIT_ODD) ;;
    draw|extents)
        # Use the bundled Linux compiler in the private build directory.
        install -m 700 prebuilts/android-emulator/linux-x86_64/lib64/vulkan/glslangValidator "$work/glslangValidator"
        cat > "$work/rect.vert" <<'GLSL'
#version 450
const vec2 vertices[6] = vec2[](
    vec2(-.75,-.5), vec2(.5,-.5), vec2(.5,.75),
    vec2(.5,.75), vec2(-.75,.75), vec2(-.75,-.5));
layout(location=0) out vec2 pos;
void main() {
    pos = vertices[gl_VertexIndex];
    gl_Position = vec4(pos, 0, 1);
}
GLSL
        cat > "$work/rect.frag" <<'GLSL'
#version 450
layout(location=0) in vec2 pos;
layout(location=0) out vec4 rgba;
void main() {
    rgba = vec4(float(pos.x > 0), float(pos.y > 0), 1, 1);
}
GLSL
        for shader in vert frag; do
            "$work/glslangValidator" -V --vn "h4_$shader" "$work/rect.$shader" -o "$work/h4-$shader.h"
        done
        flags+=(-DJ72T_DRAW -I"$work")
        if [[ $J72T_BLIT == extents ]]; then flags+=(-DJ72T_EXTENTS); fi
        ;;
    *) exit 2 ;;
esac
"$cc" "${flags[@]}" -Wall -Wextra -Werror -Ihardware/libhardware/include -Isystem/core/libsystem/include \
    -Isystem/core/libcutils/include -Iframeworks/native/vulkan/include -Iexternal/vulkan-headers/include \
    -c "$src/test-h4-queues.c" -o "$work/queue-probe.o"
"$cc" -target aarch64-linux-android36 -fuse-ld=lld -nostdlib -pie \
    -Wl,-z,max-page-size=16384,-z,now,-z,relro,--no-undefined,--dynamic-linker=/system/bin/linker64 \
    "$work"/{queue-crt.o,queue-probe.o} "$lib"/{libdl.so,libc.so} -o "$work/queue-probe"

run() {
    timeout -k 2 24 qemu-aarch64 -E LD_LIBRARY_PATH="$lib:$rt/vendor/lib64:$rt/system/lib64" \
        "$rt/linker64" "$work/queue-probe" "$@"
}
status=0
run "$old" || status=$?
[[ $status == 2 ]] || { echo "Unexpected single-queue control result $status" >&2; exit 1; }
echo "PASS rejected single-queue control"
if [[ $# -ge 4 ]]; then run "$(realpath -e "$4")" "${@:5}"; fi
