#!/usr/bin/env bash
# Build temporary resource overlays for a disposable J72t SwiftShader guest.
# Run from the J72t AOSP tree. Never use this output in a hardware export.
set -euo pipefail
umask 077
[[ $# == 2 || $# == 3 ]] || { echo 'Usage: build-vm-overlays.sh VM_VENDOR_IMG NEW_DIR [PROFILE]' >&2; exit 2; }
profile=${3:-previews-off}
case "$profile" in
    previews-off) count=3 ;;
    startup-previews-off) count=4 ;;
    home-trial) count=5 ;;
    *) echo "Unknown overlay profile" >&2; exit 2 ;;
esac
tablet=${J72T_VM_TABLET:-0}
[[ $profile != home-trial ]] || tablet=${J72T_VM_TABLET:-1}
case "$profile:$tablet" in
    *:0|home-trial:1) ;;
    *) echo 'Virtual touchscreen requires home-trial and J72T_VM_TABLET=1' >&2; exit 2 ;;
esac
wake=
if [[ -n ${J72T_VM_WAKE_BINARY:-} ]]; then
    [[ $profile == home-trial && -f $J72T_VM_WAKE_BINARY ]]
    wake=$(realpath -e "$J72T_VM_WAKE_BINARY")
    readelf -h "$wake" | grep -F AArch64
    readelf -lW "$wake" | awk '/ LOAD / {if ($NF!="0x4000" && $NF!="0x10000") exit 1; n++} END {if(!n)exit 1}'
    strings "$wake" | grep -Fx 'VirtIO atomic display power %d result %d'
fi
here=$(realpath "$(dirname "$0")")
spec=$here/vm-overlays.list
image=$(realpath "$1")
dest=$(realpath -m "$2")
[[ ! -e "$dest" && ! -L "$dest" ]]
echo "d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9  $image" | sha256sum -c -
out=$(realpath "${OUT_DIR:-out-j72t}")
host=$out/host/linux-x86
system=$out/target/product/j72t-port/system
export PATH="$PWD/prebuilts/jdk/jdk21/linux-x86/bin:$host/bin:$PATH"
key="$PWD/build/make/target/product/security/testkey"
props=$(debugfs -R 'cat /build.prop' "$image")
grep -qxF ro.hardware.vulkan=pastel <<<"$props"
grep -qxF ro.hardware.egl=angle <<<"$props"
grep -qxF ro.hw_timeout_multiplier=12 <<<"$props"
epoch=$(sed -n 's/^ro\.vendor\.build\.date\.utc=//p' <<<"$props")
[[ $epoch =~ ^[1-9][0-9]{8,9}$ ]]
export E2FSPROGS_FAKE_TIME=$epoch
debugfs -R 'stat /lib64/hw/vulkan.pastel.so' "$image" | grep -F 'Type: regular'
if debugfs -R 'stat /overlay' "$image" 2>/dev/null | grep -q Inode; then
    echo "Existing overlays require manual review" >&2
    exit 1
fi
mkdir -m700 "$dest"
tmp=$(mktemp -d "$dest/work-XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"
if [[ $profile == previews-off ]]; then
    cp "$image" vendor.img
    cmp "$image" vendor.img
    e2fsck -fn vendor.img
else
    python3 -B "$here/stage-vm-audio.py" "$image" vendor.img
fi
printf 'u:object_r:vendor_overlay_file:s0\0' > label
set_label() {
    debugfs -w -R "ea_set -f label $1 security.selinux" vendor.img
    debugfs -R "ea_get -f /dev/stdout $1 security.selinux" vendor.img | cmp - label
}
debugfs -w -R 'mkdir /overlay' vendor.img
debugfs -w -R 'sif /overlay mode 040755' vendor.img
set_label /overlay
make_overlay() {
    local name=$1 target=$2 apk=$3 id=$4 kind=$5 entry=$6 value=$7
    local file="J72tVm$name.apk"
    local path="/overlay/$file"
    aapt2 dump resources "$system/$apk" > target.txt
    grep -F "Package name=$target " target.txt
    grep -Fw "$id" target.txt | grep -E " $kind/$entry([[:space:]]|$)"
    mkdir -p res/values
    cat > AndroidManifest.xml <<XML
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="org.j72t.vm.$name" android:versionCode="1">
    <uses-sdk android:minSdkVersion="36" android:targetSdkVersion="36" />
    <overlay android:targetPackage="$target" android:isStatic="true" android:priority="10"/>
    <application android:hasCode="false"/>
</manifest>
XML
    printf '<resources><%s name="%s">%s</%s></resources>\n' "$kind" "$entry" "$value" "$kind" >res/values/config.xml
    aapt2 compile --dir res -o "$name.zip"
    aapt2 link --manifest AndroidManifest.xml -I "$system/framework/framework-res.apk" \
        --no-resource-deduping --no-resource-removal -o "$name-unsigned.apk" "$name.zip"
    signapk -J-Djava.library.path="$host/lib64" "$key.x509.pem" "$key.pk8" "$name-unsigned.apk" "$file"
    aapt2 dump resources "$file" > overlay.txt
    grep -A1 -E "resource 0x7f010000 $kind/$entry([[:space:]]|$)" overlay.txt |
        grep -Fx "      () $value"
    touch -d "@$epoch" "$file"
    debugfs -w -R "write $file $path" vendor.img
    for field in atime mtime ctime crtime; do
        debugfs -w -R "sif $path $field @$epoch" vendor.img
    done
    debugfs -w -R "sif $path mode 0100644" vendor.img
    set_label "$path"
    debugfs -R "stat $path" vendor.img |grep -E 'Type: regular +Mode: +0644'
    debugfs -R "cat $path" vendor.img | cmp - "$file"
}
# The recovery guest also sets the framework minimum applied after window
# timeouts. Preserve the original three overlays for comparison.
built=0
while read -r scope name target apk id kind entry value extra; do
    [[ -z $scope || $scope == \#* ]] && continue
    case "$scope" in
        all) ;;
        archive) [[ $profile != previews-off ]] || continue ;;
        home-trial) [[ $profile == home-trial ]] || continue ;;
        *) echo "Unknown overlay scope: $scope" >&2; exit 2 ;;
    esac
    [[ -z $extra && -n $value ]]
    make_overlay "$name" "$target" "$apk" "$id" "$kind" "$entry" "$value" </dev/null
    built=$((built + 1))
done < "$spec"
[[ $built == "$count" ]]
if [[ $tablet == 1 ]]; then
    # EventHub identifies this single-touch ABS device, but defaults to
    # relative pointer gestures without a device-specific configuration.
    idc=/usr/idc/QEMU_Virtio_Tablet.idc
    printf '%s\n' 'device.internal = 1' 'touch.deviceType = touchScreen' \
        'touch.orientationAware = 1' > tablet.idc
    touch -d "@$epoch" tablet.idc
    debugfs -w -R "write tablet.idc $idc" vendor.img
    for field in atime mtime ctime crtime; do
        debugfs -w -R "sif $idc $field @$epoch" vendor.img
    done
    debugfs -w -R "sif $idc mode 0100644" vendor.img
    printf 'u:object_r:vendor_idc_file:s0\0' > label
    set_label "$idc"
    debugfs -R "stat $idc" vendor.img | grep -E 'Type: regular +Mode: +0644'
    debugfs -R "cat $idc" vendor.img | cmp - tablet.idc
fi
if [[ -n $wake ]]; then
    composer=/bin/hw/android.hardware.composer.hwc3-service.drm
    debugfs -R "cat $composer" vendor.img > original
    echo '366c0e0b226cef3f729f311464c013675729bbc07fe2a4f80f9c96be97c7ee53  original' | sha256sum -c -
    printf 'u:object_r:hal_graphics_composer_default_exec:s0\0' > label
    debugfs -R "ea_get -f /dev/stdout $composer security.selinux" vendor.img | cmp - label
    install -m 0755 "$wake" composer
    touch -d "@$epoch" composer
    debugfs -w -R "rm $composer" vendor.img
    debugfs -w -R "write composer $composer" vendor.img
    for field in atime mtime ctime crtime; do
        debugfs -w -R "sif $composer $field @$epoch" vendor.img
    done
    debugfs -w -R "sif $composer mode 0100755" vendor.img
    debugfs -w -R "sif $composer gid 2000" vendor.img
    set_label "$composer"
    debugfs -R "stat $composer" vendor.img | grep -E 'Type: regular +Mode: +0755'
    debugfs -R "stat $composer" vendor.img | grep -E 'User: +0 +Group: +2000 '
    debugfs -R "cat $composer" vendor.img | cmp - "$wake"
fi
e2fsck -fn vendor.img
sha256sum vendor.img
mv vendor.img "$dest/vendor.img"
