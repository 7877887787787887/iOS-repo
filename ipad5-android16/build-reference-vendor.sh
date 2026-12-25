#!/usr/bin/env bash
# Host-only J72t userdebug image for disposable bring-up. No device access.
set -euo pipefail
umask 077
here=$(cd "$(dirname "$0")" && pwd)
cd "${J72T_WORK:?Set J72T_WORK}/aosp"
out=${OUT_DIR:-out-j72t}
product=$out/target/product/j72t-port
tools=$out/host/linux-x86/bin
info=$product/obj/PACKAGING/vendor_intermediates
export PATH="$PWD/$tools:/usr/sbin:/usr/bin:/sbin:/bin"
exec 9>"$J72T_WORK/.build.lock"
flock -n 9
for setting in ro.product.vendor.device=j72t-port ro.vendor.build.type=userdebug ro.board.platform=s8003; do
    grep -Fx "$setting" "$product/vendor/build.prop"
done
stage=$(mktemp -d "$J72T_WORK/.reference-XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir "$stage/result"
python3 -B "$here/check-j72t-reference.py" "$out" > "$stage/result/services.json"
cp -a "$product/vendor" "$stage/vendor"
if [[ ${J72T_REBUILD_DISPLAY:-0} == 1 ]]; then
    [[ ${J72T_VM_SWIFTSHADER:-0} == 0 ]] || { echo "Use native display only with PowerVR" >&2; exit 1; }
    grep -qx 'ro.hardware.vulkan=j72s' "$stage/vendor/build.prop"
    OUT_DIR=$out python3 -B "$here/build-tools/build-native-display.py" "$stage/display"
    native_hwc=bin/hw/android.hardware.composer.hwc3-service.drm
    native_gbm=lib64/libminigbm_gralloc.so
    install -m 0755 "$stage/display/$native_hwc" "$stage/vendor/$native_hwc"
    install -m 0644 "$stage/display/$native_gbm" "$stage/vendor/$native_gbm"
fi
# The reference Gatekeeper exposes ISharedSecret/gatekeeper. Apply the
# hal_gatekeeper_client membership used by the matching AOSP reference HAL.
v=$stage/vendor/etc/selinux
# Older product outputs inherit ram_device, which denies toolbox mkswap.
# Use Android's existing swap type only for the configured RAM device.
zram_context=$here/j72t-ui-product/android-stage/memory/sepolicy/file_contexts
grep -Fxq '/dev/block/zram0 u:object_r:swap_block_device:s0' "$zram_context"
if ! grep -qE '^/dev/block/zram0[[:space:]]' "$v/vendor_file_contexts"; then
    printf '\n' >> "$v/vendor_file_contexts"
    cat "$zram_context" >> "$v/vendor_file_contexts"
fi
mapper=$(cat "$here/j72t-ui-product/android-hal/graphics/sepolicy/service_contexts")
if ! grep -qE '^mapper/minigbm[[:space:]]' "$v/vendor_service_contexts"; then
    printf '\n%s\n' "$mapper" >> "$v/vendor_service_contexts"
fi
grep -Ex 'mapper/minigbm[[:space:]]+u:object_r:hal_graphics_mapper_service:s0' "$v/vendor_service_contexts"
s=$product/system/etc/selinux
e=$product/system/system_ext/etc/selinux
r=$product/system/product/etc/selinux
test "$(cat "$v/plat_sepolicy_vers.txt")" = 202504
test "$(cat "$v/genfs_labels_version.txt")" = 202504
# Match the userdebug board identification rule in older retained outputs.
# The emulated profile has a QEMU device tree and cannot pass this board check.
if [[ ${J72T_VM_SWIFTSHADER:-0} == 0 ]] &&
        ! grep -Fq '(type vendor_sysfs_j72t_compatible)' "$v/vendor_sepolicy.cil"; then
    cat >> "$v/vendor_sepolicy.cil" <<'CIL'
(type vendor_sysfs_j72t_compatible)
(roletype object_r vendor_sysfs_j72t_compatible)
(typeattributeset fs_type (vendor_sysfs_j72t_compatible))
(typeattributeset sysfs_type (vendor_sysfs_j72t_compatible))
(genfscon sysfs "/firmware/devicetree/base/compatible" (u object_r vendor_sysfs_j72t_compatible ((s0) (s0))))
(allow shell_202504 vendor_sysfs_j72t_compatible (file (getattr open read)))
CIL
fi
echo '(typeattributeset hal_gatekeeper_client (keystore_202504))' >> "$v/vendor_sepolicy.cil"
# Apply the product's DRM composer policy to older staged vendor builds.
cat >> "$v/vendor_sepolicy.cil" <<'CIL'
(typeattributeset halclientdomain (hal_graphics_composer_default))
(typeattributeset hal_graphics_allocator_client (hal_graphics_composer_default))
(allow hal_graphics_composer_default self (netlink_kobject_uevent_socket (create bind read)))
(allow hal_sensors_j72s system_server (binder (call)))
CIL
if [[ ${J72T_VM_SWIFTSHADER:-0} == 1 ]]; then
    # Match AOSP Goldfish's JIT permissions only in this offline VM.
    cat >> "$v/vendor_sepolicy.cil" <<'CIL'
(allow surfaceflinger self (process (execmem)))
(allow bootanim self (process (execmem)))
CIL
fi
secilc -m -M true -G -c 30 -o "$v/precompiled_sepolicy" -f /dev/null \
    "$s/plat_sepolicy.cil" "$s/plat_sepolicy_genfs_202504.cil" "$s/mapping/202504.cil" \
    "$e/system_ext_sepolicy.cil" "$e/mapping/202504.cil" \
    "$r/product_sepolicy.cil" "$r/mapping/202504.cil" \
    "$v/plat_pub_versioned.cil" "$v/vendor_sepolicy.cil"
if [[ ${J72T_VM_SWIFTSHADER:-0} == 0 ]]; then
    sepolicy-analyze "$v/precompiled_sepolicy" neverallow -n \
        'neverallow shell vendor_sysfs_j72t_compatible:file { write append create unlink setattr };'
    sepolicy-analyze "$v/precompiled_sepolicy" neverallow -n \
        'neverallow shell sysfs:file { open read };'
fi
cp "$info/file_list.txt" "$stage/files"
if [[ -n ${J72T_REFERENCE_MODULES:-} ]]; then
    : "${J72T_KERNEL_CANDIDATE:?}" "${J72T_KERNEL_BUILD:?}" "${J72T_VALIDATION_DIR:?}"
    mv "$stage/vendor/lib/modules" "$stage/previous-modules"
    mkdir "$stage/vendor/lib/modules"
    cp "$J72T_REFERENCE_MODULES"/*.ko "$J72T_REFERENCE_MODULES"/modules.{dep,load,alias,softdep} "$stage/vendor/lib/modules/"
    sed -i '/^lib\/modules\//d' "$stage/files"
    find "$stage/vendor/lib/modules" -type f -printf 'lib/modules/%f\n' | sort >> "$stage/files"
fi
# Match the UI product when repacking a retained vendor tree. Without this
# feature SystemServer skips AppWidgetService and QuickstepLauncher crashes.
widget=etc/permissions/android.software.app_widgets.xml
install -m 0644 "frameworks/native/data/etc/${widget##*/}" "$stage/vendor/$widget"
grep -Fxq "$widget" "$stage/files" || echo "$widget" >> "$stage/files"
memory=$here/j72t-ui-product/android-stage/memory/fstab.j72s.zram
install -m 0644 "$memory" "$stage/vendor/etc/fstab.j72s.zram"
# The retained product tree may predate the late-fs action.
for rel in etc/init/init.j72t.fs.rc etc/fstab.j72t; do
    install -m 0644 "$here/j72t-ui-product/${rel##*/}" "$stage/vendor/$rel"
    grep -Fxq "$rel" "$stage/files" || echo "$rel" >> "$stage/files"
done
# Supply IPower/default to Android 16 HintManagerService in both profiles.
power=$out/soong/.intermediates/hardware/interfaces/power/aidl
service=android.hardware.power-service.j72t
aidl=android.hardware.power-V6-ndk
defaults=$here/j72t-ui-product/android-stage/power
host_init_verifier "$defaults/power-j72t.rc"
OUT_DIR=$out bash "$here/build-j72t-power.sh" "$stage/$service"
install -m 0755 "$stage/$service" "$stage/vendor/bin/hw/$service"
light=bin/hw/android.hardware.light-service.j72s
OUT_DIR=$out bash "$here/build-j72t-power.sh" --lights "$stage/lights"
install -m 0755 "$stage/lights" "$stage/vendor/$light"
install -m 0644 "$power/$aidl/android_vendor_arm64_armv8-a_shared/$aidl.so" "$stage/vendor/lib64/$aidl.so"
install -m 0644 "$defaults/power-j72t.rc" "$stage/vendor/etc/init/power-j72t.rc"
fragment=$stage/vendor/etc/vintf/manifest/power-j72t.xml
VINTF_IGNORE_TARGET_FCM_VERSION=true assemble_vintf -i "$defaults/power-j72t.xml" -o "$fragment"
if grep -q 'target-level=' "$fragment"; then
    echo "Power fragment conflicts with the board compatibility level" >&2
    exit 1
fi
grep -q '<fqname>IPower/default</fqname>' "$fragment"
power_files=("bin/hw/$service" "lib64/$aidl.so" etc/init/power-j72t.rc etc/vintf/manifest/power-j72t.xml)
for rel in "${power_files[@]}"; do
    grep -Fxq "$rel" "$stage/files" || echo "$rel" >> "$stage/files"
done
rule=$(grep 'hal_power_default_exec:s0$' "$here/j72t-ui-product/android-hal/power/sepolicy/file_contexts")
grep -Fxq "$rule" "$v/vendor_file_contexts" || printf '\n%s\n' "$rule" >> "$v/vendor_file_contexts"
case ${J72T_VM_SWIFTSHADER:-0} in
    0) ;;
    1)
        # The offline QEMU machine has no Bluetooth controller. Keep the
        # board's Bluetooth declarations exclusively in its hardware profile.
        for feature in android.hardware.bluetooth android.hardware.bluetooth_le; do
            grep -Fvx "etc/permissions/$feature.xml" "$stage/files" > "$stage/filtered"
            mv "$stage/filtered" "$stage/files"
            rm -- "$stage/vendor/etc/permissions/$feature.xml"
        done
        hal=lib64/hw/vulkan.pastel.so
        src=${J72T_VM_PASTEL:-}
        if [[ -z $src ]]; then
            python3 -B "$here/build-vm-swiftshader.py" "$stage/pastel"
            src=$stage/pastel/vulkan.pastel.so
        fi
        prop=$stage/vendor/build.prop
        # ARM64 software emulation can exceed the default 60 s system_server
        # deadline during first boot. Keep the watchdog active in this VM.
        if grep -q '^ro\.hw_timeout_multiplier=' "$prop"; then
            echo "Unexpected existing hardware timeout multiplier" >&2
            exit 1
        fi
        printf '\nro.hw_timeout_multiplier=12\n' >> "$prop"
        if [[ ${J72T_VM_SKIP_ANIMATION:-0} == 1 ]]; then
            printf 'debug.sf.nobootanimation=1\n' >> "$prop"
        fi
        test "$(grep -c '^ro.hardware.vulkan=' "$prop")" = 1
        grep -qxF ro.hardware.vulkan=j72s "$prop"
        # This SwiftShader build lacks the external SYNC_FD semaphore
        # features required by the Vulkan backend. Use GL through ANGLE.
        grep -qxF ro.hardware.egl=angle "$prop"
        for lib in libEGL_angle libGLESv2_angle; do
            test -s "$product/system/lib64/$lib.so"
        done
        printf '\ndebug.renderengine.backend=skiaglthreaded\ndebug.hwui.renderer=skiagl\n' >> "$prop"
        # Let the translated software renderer compile effects on first use.
        for effect in hole_punch solid_layers solid_dimmed_layers image_layers \
            image_dimmed_layers clipped_layers shadow_layers pip_image_layers \
            transparent_image_dimmed_layers clipped_dimmed_image_layers edge_extension_shader; do
            printf 'debug.sf.prime_shader_cache.%s=false\n' "$effect" >> "$prop"
        done
        sed -i 's/^ro\.hardware\.vulkan=j72s$/ro.hardware.vulkan=pastel/' "$prop"
        python3 -B "$here/vm-keymint-properties.py" "$out/soong/soong.j72t_ui.variables" \
            "$product/system/build.prop" "$prop"
        install -m 0755 "$src" "$stage/vendor/$hal"
        gbm=${J72T_VM_MINIGBM:-}
        if [[ -z $gbm ]]; then
            python3 -B "$here/build-vm-minigbm.py" "$stage/allocator"
            gbm=$stage/allocator/libminigbm_gralloc.so
        fi
        readelf --dyn-syms --wide "$gbm" > "$stage/gbm.symbols"
        for symbol in drmIsMaster drmDropMaster; do
            grep -Eq "UND +$symbol$" "$stage/gbm.symbols" || {
                echo "Rebuild VM minigbm with display ownership handoff ($symbol missing)" >&2
                exit 1
            }
        done
        install -m 0644 "$gbm" "$stage/vendor/lib64/libminigbm_gralloc.so"
        composer=bin/hw/android.hardware.composer.hwc3-service.drm
        hwc=${J72T_VM_COMPOSER:-}
        if [[ -z $hwc ]]; then
            python3 -B "$here/build-vm-composer.py" "$stage/composer"
            hwc=$stage/composer/${composer##*/}
        fi
        install -m 0755 "$hwc" "$stage/vendor/$composer"
        echo '/vendor/lib64/hw/vulkan\.pastel\.so u:object_r:same_process_hal_file:s0' >> "$v/vendor_file_contexts"
        echo "$hal" >> "$stage/files"
        ;;
    *) echo "J72T_VM_SWIFTSHADER must be 0 or 1" >&2; exit 2 ;;
esac
for name in com.android.hardware.gatekeeper.nonsecure com.android.hardware.keymint.rust_nonsecure; do
    test ! -e "$stage/vendor/apex/$name.apex"
    cp "$product/obj/ETC/${name}_intermediates/$name.apex" "$stage/vendor/apex/"
    printf '%s\n' "apex/$name.apex" >> "$stage/files"
done
image=$stage/result/vendor.img
# Pin ext4 creation, file metadata and debugfs label updates to the same
# vendor build. Otherwise the launcher digest changes on each repack.
epoch=$(sed -n 's/^ro\.vendor\.build\.date\.utc=//p' "$product/vendor/build.prop")
[[ $epoch =~ ^[1-9][0-9]{8,9}$ ]] || { echo "Invalid vendor build timestamp" >&2; exit 1; }
export E2FSPROGS_FAKE_TIME=$epoch
sed '/^timestamp=/d' "$info/vendor_image_info.txt" > "$stage/image_info.txt"
printf '\ntimestamp=%s\n' "$epoch" >> "$stage/image_info.txt"
build_image --input-directory-filter-file "$stage/files" "$stage/vendor" \
    "$stage/image_info.txt" "$image" "$product/system"
debugfs -R 'cat /etc/fstab.j72s.zram' "$image" | cmp - "$memory"
if [[ ${J72T_REBUILD_DISPLAY:-0} == 1 ]]; then
    for rel in "$native_hwc" "$native_gbm" lib64/hw/vulkan.j72s.so; do
        debugfs -R "cat /$rel" "$image" | cmp - "$stage/vendor/$rel"
    done
fi
debugfs -R "cat /$widget" "$image" | cmp - "$stage/vendor/$widget"
printf 'u:object_r:vendor_configs_file:s0\0' > "$stage/widget.label"
debugfs -R "ea_get -f /dev/stdout /$widget security.selinux" "$image" | cmp - "$stage/widget.label"
for feature in android.hardware.bluetooth android.hardware.bluetooth_le; do
    path=etc/permissions/$feature.xml
    if [[ ${J72T_VM_SWIFTSHADER:-0} == 1 ]]; then
        if debugfs -R "stat /$path" "$image" 2>/dev/null | grep -q '^Inode:'; then
            echo "Unexpected emulated Bluetooth feature" >&2
            exit 1
        fi
    else
        debugfs -R "cat /$path" "$image" | cmp - "$product/vendor/$path"
    fi
done
debugfs -R 'cat /etc/selinux/vendor_file_contexts' "$image" |
    awk '$1 == "/dev/block/zram0" { count++; if (NF != 2 || $2 != "u:object_r:swap_block_device:s0") bad=1 }
         END { exit (count != 1 || bad) }'
for rel in etc/init/init.j72t.fs.rc etc/fstab.j72t; do
    debugfs -R "cat /$rel" "$image" | cmp - "$stage/vendor/$rel"
done
for rel in "${power_files[@]}" "$light"; do
    debugfs -R "cat /$rel" "$image" | cmp - "$stage/vendor/$rel"
done
printf 'u:object_r:hal_light_j72s_exec:s0\0' > "$stage/light.label"
debugfs -R "ea_get -f /dev/stdout /$light security.selinux" "$image" | cmp - "$stage/light.label"
# The retained product's compiled contexts predate the J72t service.
printf 'u:object_r:hal_power_default_exec:s0\0' > "$stage/power.label"
debugfs -w -R "ea_set -f $stage/power.label /bin/hw/$service security.selinux" "$image"
debugfs -R "ea_get -f /dev/stdout /bin/hw/$service security.selinux" "$image" | cmp - "$stage/power.label"
if [[ ${J72T_VM_SWIFTSHADER:-0} == 1 ]]; then
    printf 'u:object_r:same_process_hal_file:s0\0' > "$stage/hal.label"
    debugfs -w -R "ea_set -f $stage/hal.label /$hal security.selinux" "$image"
    debugfs -R "ea_get -f /dev/stdout /$hal security.selinux" "$image" | cmp - "$stage/hal.label"
    debugfs -R "cat /$hal" "$image" | cmp - "$src"
    debugfs -R 'cat /lib64/libminigbm_gralloc.so' "$image" | cmp - "$gbm"
    debugfs -R "cat /$composer" "$image" | cmp - "$hwc"
    printf 'u:object_r:hal_graphics_composer_default_exec:s0\0' > "$stage/composer.label"
    debugfs -R "ea_get -f /dev/stdout /$composer security.selinux" "$image" | cmp - "$stage/composer.label"
    debugfs -R 'ea_get -f /dev/stdout /lib64/libminigbm_gralloc.so security.selinux' "$image" | cmp - "$stage/hal.label"
    debugfs -R 'cat /build.prop' "$image" | grep -Fx ro.hardware.vulkan=pastel
    debugfs -R 'cat /build.prop' "$image" | grep -Fx ro.hw_timeout_multiplier=12
    if [[ ${J72T_VM_SKIP_ANIMATION:-0} == 1 ]]; then
        debugfs -R 'cat /build.prop' "$image" | grep -Fx debug.sf.nobootanimation=1
    fi
    debugfs -R 'cat /build.prop' "$image" | grep -Fx debug.renderengine.backend=skiaglthreaded
    debugfs -R 'cat /build.prop' "$image" | cmp - "$stage/vendor/build.prop"
    echo "VM only. SwiftShader software Vulkan." > "$stage/result/VM-ONLY.txt"
fi
e2fsck -fn "$image"
debugfs -R 'cat /etc/selinux/vendor_service_contexts' "$image" | grep -Ex 'mapper/minigbm[[:space:]]+u:object_r:hal_graphics_mapper_service:s0'
python3 -B - "$stage" "$product" <<'PY'
from pathlib import Path
import hashlib, json, subprocess, sys
stage, product = map(Path, sys.argv[1:])
image = stage / "result/vendor.img"
for item in json.loads((stage / "result/services.json").read_text()):
    path = "/apex/" + item["module"] + ".apex"
    def read(cmd):
        return subprocess.check_output(["/usr/sbin/debugfs", "-R", cmd, image], stderr=subprocess.DEVNULL)
    if hashlib.sha256(read("cat " + path)).hexdigest() != item["sha256"]:
        raise ValueError(f"Embedded APEX mismatch {path}")
    label = read(f"ea_get -f /dev/stdout {path} security.selinux").rstrip(b"\0")
    if label != b"u:object_r:vendor_apex_file:s0":
        raise ValueError(f"Wrong vendor APEX label {path}: {label}")
    print("Verified embedded package and label", path)
PY
(
    cd "$stage/result"
    echo "TEST ONLY. Software credentials. No hardware isolation. No real accounts or persistent data." > HOST-ONLY.txt
    sha256sum vendor.img services.json HOST-ONLY.txt > SHA256SUMS
    sha256sum --strict -c SHA256SUMS
)
if [[ -n ${J72T_REFERENCE_MODULES:-} ]]; then
    bash "$here/build-tools/verify-vendor-drivers.sh" "$image"
    if [[ ${J72T_VM_SWIFTSHADER:-0} == 1 ]]; then
        echo "QEMU software rendering only. Never stage this image on the tablet." > "$stage/result/VM-ONLY.txt"
    fi
fi
mv -T "$stage/result" "$J72T_WORK/j72t-reference-${stage##*-}"
echo "Host-only candidate at $J72T_WORK/j72t-reference-${stage##*-}"
