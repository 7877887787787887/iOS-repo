#!/usr/bin/env bash
# Compile isolated DART and NVMe objects. No device tree or boot partition writes.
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
99dfe606ee8b383833e2ea791b99f7eae41e652415462210a389f2f1e02274ae  $src/drivers/pci/controller/pcie-apple-h9p.c
d8e800077a313ccac29f5d9c5cc3cd336e19a66335f38f717f0d394fbbbbaa2a  $src/drivers/iommu/apple-dart.c
cdf7efdad582133104dfe6253ba15ad1d8e80c1697e7ce0c560640b30a64e839  $src/include/linux/apple-ans.h
1e8f4b4cbad4610b71424bab4c47eac4edcd675f6efc13afd0e4d74474a6f96a  $saved/.config
HASH
}
check_inputs
mkdir "$out"
cp "$saved/.config" "$out/.config"
cp "$src/include/linux/apple-ans.h" "$out/apple-ans.h"
sed -i '/^struct device;$/a int apple_ans_dart_stop(struct device *dev);\nint apple_ans_dart_can_stop(struct device *dev);\nint j72t_ans_begin(struct device *dev);\nint j72t_ans_confirm(struct device *dev, int result);' "$out/apple-ans.h"
sed '/^struct apple_h9p_nvmmu {$/a\	u32 j72t_phase;' "$src/drivers/pci/controller/pcie-apple-h9p.c" >"$out/pcie-apple-h9p.c"
cat "$here/j72t-ans-port.inc" "$here/j72t-ans-isolate.inc" "$here/j72t-ans-receive.inc" >>"$out/pcie-apple-h9p.c"
cat "$src/drivers/iommu/apple-dart.c" >"$out/apple-dart.c"
printf '\n#include <linux/kexec.h>\n#include <linux/apple-ans.h>\n' >>"$out/apple-dart.c"
cat "$here/j72t-ans-dart.inc" >>"$out/apple-dart.c"
python3 -B "$here/prepare-ans-nvme.py" "$src/drivers/nvme/host" "$out"
{
    grep -E '^#define S8003_RC_PORT_(CTL_ENABLE|CTL_RESET|PWR_ON|PWR_REFCLK_NOGATE|REFCLK_ON|READY_DONE)[[:space:]]' "$out/pcie-apple-h9p.c"
    sed -n '/^static bool j72t_ans_port_valid(/,/^}/p' "$out/pcie-apple-h9p.c"
} >"$out/port-test-routines.h"
sed -n '/^enum j72t_ans_phase {/,/^EXPORT_SYMBOL_GPL(j72t_ans_confirm);/p' "$out/pcie-apple-h9p.c" >"$out/phase-test.h"
for fixture in dart nvme port isolate; do
    gcc -std=c11 -Wall -Wextra -Werror -fsanitize=undefined -fno-sanitize-recover=all \
        -I"$out" -o "$out/test-$fixture" "$here/test-ans-$fixture.c"
    "$out/test-$fixture"
done
export src out
unshare -Ur -m bash -se <<'BUILD'
mount --make-rprivate /
mount --bind "$out/pcie-apple-h9p.c" "$src/drivers/pci/controller/pcie-apple-h9p.c"
mount --bind "$out/apple-ans.h" "$src/include/linux/apple-ans.h"
mount --bind "$out/apple-dart.c" "$src/drivers/iommu/apple-dart.c"
for item in pci.c pci-apple-ans.c pci-internal.h; do
    mount --bind "$out/$item" "$src/drivers/nvme/host/$item"
done
make -s -C "$src" O="$out" olddefconfig
make -s -C "$src" O="$out" -j8 drivers/iommu/apple-dart.o drivers/pci/controller/pcie-apple-h9p.o drivers/nvme/host/pci.o drivers/nvme/host/pci-apple-ans.o
BUILD
check_inputs
cmp "$saved/.config" "$out/.config"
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
llvm-nm "$host" | grep ' t j72t_ans_isolate$'
llvm-nm "$host" | grep ' t j72t_ans_receive$'
llvm-nm "$host" | grep ' T j72t_ans_begin$'
llvm-nm "$host" | grep ' T j72t_ans_confirm$'
llvm-nm "$out/nvme-check.o" | grep ' t j72t_ans_controller_handoff$'

make -s -C "$src" O="$out" DTC_FLAGS=-@ -j4 apple/s8003-j71t.dtb apple/s8003-j72t.dtb
python3 -B "$here/check-ans-boards.py" "$out/arch/arm64/boot/dts/apple"
