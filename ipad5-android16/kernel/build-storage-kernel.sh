#!/usr/bin/env bash
# Run in the existing J72t WSL workspace. Never replace the active AOSP inputs.
set -euo pipefail
base=${J72T_WORK:?Set J72T_WORK to the absolute workspace directory}
src=$base/kernel-source
out=$base/kernel-storage-build
here=$(cd "$(dirname "$0")" && pwd)
android=false
if [[ ${1:-} == --android ]]; then
    shift
    android=true
    src=$base/kernel-android-source
    out=$base/kernel-android-v2
fi
export PATH="$base/aosp/prebuilts/clang/host/linux-x86/clang-r547379/bin:/usr/bin:/usr/sbin:/bin"
export ARCH=arm64 LLVM=1
cd "$src"
mkdir -p "$out"
exec 9>"$out/.lock"
flock -n 9
if [[ ! -e drivers/md/dm-default-key.c ]]; then
    patch --dry-run --batch --forward --fuzz=0 -p1 -i "$here/j72t-android-storage.patch"
    patch --batch --forward --fuzz=0 -p1 -i "$here/j72t-android-storage.patch"
fi
patch --dry-run --force --fuzz=0 -R -p1 -i "$here/j72t-android-storage.patch"
if $android; then
    if [[ ! -e net/netfilter/xt_quota2.c ]]; then
        patch --dry-run --batch --forward --fuzz=0 -p1 -i "$here/j72t-android-services.patch"
        patch --batch --forward --fuzz=0 -p1 -i "$here/j72t-android-services.patch"
    fi
    patch --dry-run --force --fuzz=0 -R -p1 -i "$here/j72t-android-services.patch"
    if [[ ! -e drivers/staging/android/ashmem-legacy.c ]]; then
        patch --dry-run --batch --forward --fuzz=0 -p1 -i "$here/j72t-ashmem.patch"
        patch --batch --forward --fuzz=0 -p1 -i "$here/j72t-ashmem.patch"
    fi
    patch --dry-run --force --fuzz=0 -R -p1 -i "$here/j72t-ashmem.patch"
    fence_patch=$here/j72t-drm-fence-names.patch
    if ! grep -q '^struct drm_crtc_named_fence {' drivers/gpu/drm/drm_crtc.c; then
        patch --dry-run --batch --forward --fuzz=0 -p1 -i "$fence_patch"
        patch --batch --forward --fuzz=0 -p1 -i "$fence_patch"
    fi
    patch --dry-run --force --fuzz=0 -R -p1 -i "$fence_patch"
    if [[ ! -e "$out/.config" ]]; then
        python3 -B "$here/android-kconfig.py" --prepare
    fi
else
    if [[ ! -f "$out/.config" ]]; then
        cp "$base/kernel/candidate.config" "$out/.config"
    fi
    scripts/config --file "$out/.config" --enable DM_DEFAULT_KEY --enable F2FS_FS_SECURITY
fi
build() {
    nice -n 8 make -j"${KERNEL_JOBS:-3}" O="$out" "$@"
}
build olddefconfig
if $android; then
    python3 -B "$here/android-kconfig.py" | tee "$out/android-kconfig.json"
    build drivers/staging/android/ashmem-legacy.o mm/memfd.o mm/memfd-ashmem-shim.o mm/shmem.o \
        fs/verity/verify.o fs/fuse/dev.o net/netfilter/xt_quota2.o net/netfilter/xt_IDLETIMER.o \
        drivers/misc/uid_sys_stats.o drivers/cpufreq/cpufreq_times.o drivers/cpufreq/cpufreq.o \
        kernel/fork.o kernel/sched/build_policy.o fs/proc/base.o net/sched/act_bpf.o net/sched/cls_bpf.o \
        net/ipv4/netfilter/iptable_filter.o net/ipv6/netfilter/ip6table_filter.o \
        drivers/gpu/drm/imagination/pvr_apple_s8003.o drivers/input/touchscreen/apple_z2.o drivers/nvme/host/pci.o
fi
for option in ARM64_16K_PAGES ANDROID_BINDER_IPC ANDROID_BINDERFS SECURITY_SELINUX BLK_DEV_DM DM_DEFAULT_KEY BLK_INLINE_ENCRYPTION BLK_INLINE_ENCRYPTION_FALLBACK FS_ENCRYPTION FS_ENCRYPTION_INLINE_CRYPT F2FS_FS_SECURITY EXT4_FS_SECURITY PCIE_APPLE_H9P; do
    grep -Fx "CONFIG_$option=y" "$out/.config"
done
build drivers/md/dm-default-key.o block/bio.o block/blk-crypto-fallback.o fs/crypto/block.o fs/f2fs/data.o drivers/gpu/drm/adbe/adbe_drv.o apple/s8003-j72t.dtb
cmp "$out/arch/arm64/boot/dts/apple/s8003-j72t.dtb" "$base/kernel/s8003-j72t.dtb"
echo "J72t objects and matching DTB passed"
if [[ ${1:-} == --full ]]; then
    build Image.gz modules
    if $android; then
        # Re-run dependency evaluation before staging to guard against WSL clock drift.
        sleep 3
        build Image.gz modules > "$out/recheck.log" 2>&1
        if grep -qi 'clock skew' "$out/recheck.log"; then
            echo 'Timestamp warning repeated during kernel recheck.' >&2
            exit 1
        fi
        for symbol in cpufreq_acct_update_power uid_process_exit ashmem_memfd_ioctl; do
            grep -Eq "[[:space:]]${symbol}(\\.|$)" "$out/System.map"
        done
    fi
    echo "J72t kernel and modules compiled"
    stage=$(mktemp -d "$base/j72t-storage-XXXXXXXX")
    echo "Staging into $stage"
    if $android; then
        cp "$out/android-kconfig.json" "$out/recheck.log" "$stage/"
    fi
    bundle=$stage/kernel
    mkdir "$bundle"
    cp "$out/arch/arm64/boot/Image.gz" "$out/arch/arm64/boot/dts/apple/s8003-j72t.dtb" "$bundle/"
    cp "$out/.config" "$bundle/candidate.config"
    cp "$out/include/config/kernel.release" "$bundle/kernel-release.txt"
    build modules_install INSTALL_MOD_PATH="$stage/installed" INSTALL_MOD_STRIP=1
    release=$(cat "$bundle/kernel-release.txt")
    modules="$stage/installed/lib/modules/$release"
    tar --exclude='./lib/modules/*/build' --exclude='./lib/modules/*/source' \
        -C "$stage/installed" -czf "$bundle/modules.tar.gz" .
    cd "$bundle"
    sha256sum Image.gz s8003-j72t.dtb candidate.config modules.tar.gz kernel-release.txt > SHA256SUMS
    scripts=$base/aosp/device/apple/j72t-port/scripts
    python3 "$scripts/stage_j72s_early_storage.py" --transport internal-nvme "$bundle" "$stage/early"
    tar -C "$stage/early" -czf j72t-internal-nvme-overlay.tar.gz .
    sha256sum j72t-internal-nvme-overlay.tar.gz >> SHA256SUMS
    sha256sum --check --strict SHA256SUMS
    python3 "$scripts/vendor_modules.py" "$modules" "$stage/vendor-modules" --audio --wireless --coprocessors
    if $android; then
        cp "$modules/kernel/drivers/clk/clk-apple-nco.ko" "$stage/vendor-modules/"
        python3 -B "$here/check-module-versions.py" "$out" "$stage/early" "$stage/vendor-modules" \
            > "$stage/module-versions.json"
    fi
    echo "Staged separate kernel candidate and matching modules in $stage"
fi
