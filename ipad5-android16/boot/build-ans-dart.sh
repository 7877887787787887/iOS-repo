#!/usr/bin/env bash
# Compile isolated DART and NVMe objects. No device tree or boot partition writes.
set -euo pipefail
umask 077
[[ $# == 4 || ( $# == 5 && ( $5 == --full || $5 == --orchard ) ) ]] || { echo "Expected CANDIDATE SAVED_BUILD AOSP NEW_OUTPUT [--full|--orchard]" >&2; exit 2; }
export full=${5:-}
src=$(realpath -e "$1")/src
saved=$(realpath -e "$2")
aosp=$(realpath -e "$3")
out=$(realpath -m "$4")
here=$(dirname "$(realpath "$0")")
export ARCH=arm64 LLVM=1 LOCALVERSION=-j72t-android-dev16k
export PATH="$aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
config=1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a
if [[ $full == --orchard ]]; then
    config=9d7e8d5a90c5e82bea799ebbd8582fb6c37d0c01ee4631686f0830d8889dac92
    export LOCALVERSION=-orchard-j72t-ans-16k
    export KBUILD_BUILD_TIMESTAMP="2026-12-27T00:00:00Z" KBUILD_BUILD_USER=orchard KBUILD_BUILD_HOST=j72t
fi
check_inputs() {
    if [[ $full == --orchard ]]; then
        [[ $(cat "$src/../REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
        echo "89cc837bfe61a690ea84920c9ca489a462dc28d97191d31212208f9365f2461d  $src/kernel/reboot.c" | sha256sum -c -
    fi
    if [[ $full == --full ]]; then
        [[ $(cat "$src/../REVISION") == e136b3fde9b50e4cb8b4f097bf4ecd7edf89c6df ]]
        echo "783764bdebeace63653dbf898287a10e11a7c928c9360a18c5d8958364f67eac  $saved/reboot.c" | sha256sum -c -
    fi
    sha256sum -c - <<HASH
a2be7b963555d24a31d685e90264a692ae31ef00e98fa2cc3acc3528c6d3ee3e  $src/kernel/kexec_core.c
27319186975ad04fb7d73dc61f6e0d2aa250f064318b8f90dfb2d88ecc4a286a  $src/arch/arm64/include/asm/kexec.h
bcf5fa0a3cf7efaef0d9f906119eff35c3e4629d4368d1d5c19fc1bed53ebdb3  $src/arch/arm64/kernel/machine_kexec_file.c
99dfe606ee8b383833e2ea791b99f7eae41e652415462210a389f2f1e02274ae  $src/drivers/pci/controller/pcie-apple-h9p.c
4f8156711389a6af305f7b790f13a15e2d0373cf39b7747e1bc1bd79098d2123  $src/scripts/Makefile.asm-headers
d8e800077a313ccac29f5d9c5cc3cd336e19a66335f38f717f0d394fbbbbaa2a  $src/drivers/iommu/apple-dart.c
cdf7efdad582133104dfe6253ba15ad1d8e80c1697e7ce0c560640b30a64e839  $src/include/linux/apple-ans.h
$config  $saved/.config
HASH
}
check_inputs
mkdir "$out"
# Kbuild runs in the output directory alongside our generated test headers.
# Keep its stale-wrapper search from expanding *.h in that directory.
sed "s/-name \*\.h)/-name '*.h')/" "$src/scripts/Makefile.asm-headers" >"$out/Makefile.asm-headers"
grep -Fq "find \$(obj) -name '*.h'" "$out/Makefile.asm-headers"
cp "$saved/.config" "$out/.config"
if [[ $full == --full ]]; then cp "$saved/reboot.c" "$out/reboot.c"; fi
cp "$src/include/linux/apple-ans.h" "$out/apple-ans.h"
sed -i '/^struct device;$/a int apple_ans_dart_stop(struct device *dev);\nint apple_ans_dart_can_stop(struct device *dev);\nint j72t_ans_begin(struct device *dev);\nint j72t_ans_confirm(struct device *dev, int result);' "$out/apple-ans.h"
python3 -B "$here/prepare-ans-host.py" "$src/drivers/pci/controller/pcie-apple-h9p.c" "$out/pcie-apple-h9p.c"
python3 -B "$here/prepare-ans-kexec.py" "$src" "$out"
cat "$src/drivers/iommu/apple-dart.c" >"$out/apple-dart.c"
printf '\n#include <linux/kexec.h>\n#include <linux/apple-ans.h>\n' >>"$out/apple-dart.c"
cat "$here/j72t-ans-dart.inc" >>"$out/apple-dart.c"
python3 -B "$here/prepare-ans-nvme.py" "$src/drivers/nvme/host" "$out"
{
    grep -E '^#define S8003_RC_PORT_(CTL_ENABLE|CTL_RESET|PWR_ON|PWR_REFCLK_NOGATE|REFCLK_ON|READY_DONE)[[:space:]]' "$out/pcie-apple-h9p.c"
    sed -n '/^static bool j72t_ans_port_valid(/,/^}/p' "$out/pcie-apple-h9p.c"
} >"$out/port-test-routines.h"
sed -n '/^enum j72t_ans_phase {/,/^EXPORT_SYMBOL_GPL(j72t_ans_confirm);/p' "$out/pcie-apple-h9p.c" >"$out/phase-test.h"
sed -n '/^static int apple_s8003_setup_ports(/,/^}/p' "$out/pcie-apple-h9p.c" >"$out/probe-ports.h"
sed -n '/^int kernel_kexec(void)/,/^}/p' "$out/kexec_core.c" >"$out/gate-core.h"
sed -n '/^static void nvme_shutdown(/,/^}/p' "$out/pci.c" >"$out/gate-nvme.h"
sed -n '/^static void apple_h9p_pcie_shutdown(/,/^}/p' "$out/pcie-apple-h9p.c" >"$out/gate-host.h"
for fixture in dart nvme port isolate probe gate; do
    gcc -std=c11 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all \
        -I"$out" -o "$out/test-$fixture" "$here/test-ans-$fixture.c"
    "$out/test-$fixture"
done
export src out
unshare -Ur -m bash -se <<'BUILD'
mount --make-rprivate /
mount --bind "$out/Makefile.asm-headers" "$src/scripts/Makefile.asm-headers"
if [[ $full == --full ]]; then mount --bind "$out/reboot.c" "$src/kernel/reboot.c"; fi
mount --bind "$out/kexec.h" "$src/arch/arm64/include/asm/kexec.h"
mount --bind "$out/machine_kexec_file.c" "$src/arch/arm64/kernel/machine_kexec_file.c"
mount --bind "$out/kexec_core.c" "$src/kernel/kexec_core.c"
mount --bind "$out/pcie-apple-h9p.c" "$src/drivers/pci/controller/pcie-apple-h9p.c"
mount --bind "$out/apple-ans.h" "$src/include/linux/apple-ans.h"
mount --bind "$out/apple-dart.c" "$src/drivers/iommu/apple-dart.c"
for item in pci.c pci-apple-ans.c pci-internal.h; do
    mount --bind "$out/$item" "$src/drivers/nvme/host/$item"
done
make -s -C "$src" O="$out" olddefconfig
if [[ -n $full ]]; then
    make -C "$src" O="$out" -j"$(nproc)" Image.gz modules
fi
make -s -C "$src" O="$out" -j8 kernel/kexec_core.o arch/arm64/kernel/machine_kexec_file.o drivers/iommu/apple-dart.o drivers/pci/controller/pcie-apple-h9p.o drivers/nvme/host/pci.o drivers/nvme/host/pci-apple-ans.o
BUILD
check_inputs
if [[ $full == --orchard ]]; then
    python3 -B "$here/check-orchard-sender.py" "$saved/.config" "$out"
else
    cmp "$saved/.config" "$out/.config"
fi
object="$out/drivers/iommu/apple-dart.o"
llvm-nm "$object" | grep ' T apple_ans_dart_stop$'
llvm-readelf -h "$object" | grep 'Machine:.*AArch64'
sha256sum "$object"
nvme="$out/drivers/nvme/host"
ld.lld -r "$nvme/pci.o" "$nvme/pci-apple-ans.o" -o "$out/nvme-check.o"
llvm-nm "$out/nvme-check.o" | grep ' t j72t_ans_prepare$'
llvm-nm "$out/nvme-check.o" | grep ' U apple_ans_dart_stop$'
llvm-nm "$out/nvme-check.o" | grep ' [DR] nvme_pci_apple_ans_ops$'
llvm-readelf -h "$out/nvme-check.o" | grep 'Machine:.*AArch64'

host="$out/drivers/pci/controller/pcie-apple-h9p.o"
core="$out/kernel/kexec_core.o"
llvm-nm -u "$out/nvme-check.o" >"$out/module-refs"
llvm-nm "$core" "$host" "$object" >"$out/providers"
if grep -q ' U kexec_in_progress$' "$out/module-refs"; then exit 1; fi
for sym in kexec_reboot_in_progress j72t_ans_nvme_done j72t_ans_sending j72t_ans_begin j72t_ans_confirm apple_ans_dart_stop; do
    grep -q " U $sym$" "$out/module-refs"
    grep -q " __export_symbol_$sym$" "$out/providers"
done
echo "PASS NVMe module handoff references have matching kernel exports"
llvm-nm "$host" | grep ' t j72t_ans_isolate$'
llvm-nm "$host" | grep ' t j72t_ans_receive$'
llvm-nm "$host" | grep ' T j72t_ans_begin$'
llvm-nm "$host" | grep ' T j72t_ans_confirm$'
llvm-nm "$out/nvme-check.o" | grep ' t j72t_ans_controller_handoff$'

make -s -C "$src" O="$out" DTC_FLAGS=-@ -j4 apple/s8003-j71t.dtb apple/s8003-j72t.dtb
python3 -B "$here/check-ans-boards.py" "$out/arch/arm64/boot/dts/apple"
if [[ $full == --full ]]; then
    python3 -B "$here/check-ans-kernel.py" "$out" --create
fi
