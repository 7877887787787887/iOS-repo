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
# The reference Gatekeeper exposes ISharedSecret/gatekeeper. Apply the
# hal_gatekeeper_client membership used by the matching AOSP reference HAL.
v=$stage/vendor/etc/selinux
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
cp "$info/file_list.txt" "$stage/files"
case ${J72T_VM_SWIFTSHADER:-0} in
    0) ;;
    1)
        hal=lib64/hw/vulkan.pastel.so
        src=$out/soong/.intermediates/external/swiftshader/src/vulkan.pastel/android_vendor_arm64_armv8-a_shared/vulkan.pastel.so
        prop=$stage/vendor/build.prop
        test "$(grep -c '^ro.hardware.vulkan=' "$prop")" = 1
        grep -qxF ro.hardware.vulkan=j72s "$prop"
        # This SwiftShader build lacks the external SYNC_FD semaphore
        # features required by the Vulkan backend. Use GL through ANGLE.
        grep -qxF ro.hardware.egl=angle "$prop"
        for lib in libEGL_angle libGLESv2_angle; do
            test -s "$product/system/lib64/$lib.so"
        done
        printf '\ndebug.renderengine.backend=skiaglthreaded\ndebug.hwui.renderer=skiagl\n' >> "$prop"
        sed -i 's/^ro\.hardware\.vulkan=j72s$/ro.hardware.vulkan=pastel/' "$prop"
        install -m 0755 "$src" "$stage/vendor/$hal"
        gbm=${J72T_VM_MINIGBM:-}
        if [[ -z $gbm ]]; then
            python3 -B "$here/build-vm-minigbm.py" "$stage/allocator"
            gbm=$stage/allocator/libminigbm_gralloc.so
        fi
        install -m 0644 "$gbm" "$stage/vendor/lib64/libminigbm_gralloc.so"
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
build_image --input-directory-filter-file "$stage/files" "$stage/vendor" \
    "$info/vendor_image_info.txt" "$image" "$product/system"
if [[ ${J72T_VM_SWIFTSHADER:-0} == 1 ]]; then
    # The product's compiled file contexts predate this VM-only HAL.
    printf 'u:object_r:same_process_hal_file:s0\0' > "$stage/hal.label"
    debugfs -w -R "ea_set -f $stage/hal.label /$hal security.selinux" "$image"
    debugfs -R "ea_get -f /dev/stdout /$hal security.selinux" "$image" | cmp - "$stage/hal.label"
    debugfs -R "cat /$hal" "$image" | cmp - "$src"
    debugfs -R 'cat /lib64/libminigbm_gralloc.so' "$image" | cmp - "$gbm"
    debugfs -R 'ea_get -f /dev/stdout /lib64/libminigbm_gralloc.so security.selinux' "$image" | cmp - "$stage/hal.label"
    debugfs -R 'cat /build.prop' "$image" | grep -Fx ro.hardware.vulkan=pastel
    debugfs -R 'cat /build.prop' "$image" | grep -Fx debug.renderengine.backend=skiaglthreaded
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
mv -T "$stage/result" "$J72T_WORK/j72t-reference-${stage##*-}"
echo "Host-only candidate at $J72T_WORK/j72t-reference-${stage##*-}"
