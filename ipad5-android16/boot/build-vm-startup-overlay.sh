#!/usr/bin/env bash
# Apply a static resource overlay to a copy of the pinned VM input.
# Keep the HAL, feature XML, SELinux, stored preferences and keyguard intact.
set -euo pipefail
umask 077
[[ $# == 5 ]] || { echo "Usage: $0 AOSP TARGET_APK VENDOR_IMG NEW_DIR bluetooth|snapshots|motion|launch|half|quick|fade|fade-only" >&2; exit 2; }
boot=$(dirname "$(realpath -e "$0")")
a=$(realpath -e "$1")
apk=$(realpath -e "$2")
vendor=$(realpath -e "$3")
export PATH="$a/prebuilts/jdk/jdk21/linux-x86/bin:$a/prebuilts/sdk/tools/linux/bin:/usr/sbin:/usr/bin:/bin"
export LC_ALL=C TZ=UTC
verify() { [[ $(sha256sum < "$1" | cut -d' ' -f1) == "$2" ]]; }
case "$5" in
    bluetooth)
        verify "$apk" 81063a19f35cd1f39cd0e1016c58d9f24be8b6070888b957f44b39a104b79ce9
        verify "$vendor" 9f69a6a3b8aca5838a63645e578eb71a43d576995ef61baddadfabbd927d6117
        target=com.android.providers.settings name=bluetoothdefaults file=J72tVmBluetoothDefaults.apk
        id=0x7f02000e entry=def_bluetooth_on previous=true value=false
        expected=a8e100fa4d7e56785f078d3168d235a548d4e919ce936fb9ffb5c3dc25583ca7
        ;;
    snapshots)
        verify "$apk" b7f26f2c1e0b3833bcc51dc1f4fb02d843a52e5177b6adc29e8353adc267bff4
        verify "$vendor" a8e100fa4d7e56785f078d3168d235a548d4e919ce936fb9ffb5c3dc25583ca7
        target=android name=snapshots file=J72tVmSnapshots.apk
        id=0x01110140 entry=config_disableTaskSnapshots previous=false value=true
        expected=d7d10e166d3f89ad4b18057dc7aa43390100339f6ee80da5fd89dfc7e66f3f77
        ;;
    motion|half|quick)
        verify "$apk" 81063a19f35cd1f39cd0e1016c58d9f24be8b6070888b957f44b39a104b79ce9
        if [[ $5 == quick ]]; then
            verify "$vendor" 57576d113164130efbbe2ff435606c1f9fd9533bea59642e950e2ccd164b62b4
            expected=cc2d2be29f10b61e91767e559310f620274f1d978ff88dd3af5dfcf1b8ecca90
        elif [[ $5 == half ]]; then
            verify "$vendor" c1e936222416152ca690bdf9c14b3a5276e494aea1e27aeecff413989e507454
            expected=f65700d90d2768dea0cea02dfcb5aad3c4bfe6cfb8769af17dbf1c36218ed5d9
        else
            verify "$vendor" d7d10e166d3f89ad4b18057dc7aa43390100339f6ee80da5fd89dfc7e66f3f77
            expected=6b3eaccfc4e1213b2cacdc17e834ca4fea6268a25ed20e07e1e5e07d3ddf73a4
        fi
        target=com.android.providers.settings name=motion file=J72tVmMotion.apk
        ;;
    launch|fade|fade-only)
        verify "$apk" f78437d4d4de997d0aa3f4bbb9c77f734a0c647e5a6ce101c7eef926512c87f1
        target=com.android.systemui name=launch file=J72tVmLaunch.apk
        fields=(app_reveal_anim_delay app_reveal_anim_duration app_reveal_icon_fade_out_duration exit_animation_type)
        defaults=(83 266 133 0)
        if [[ $5 == fade-only ]]; then
            verify "$vendor" b7ed4ce4f2f0477929d941772cc59aaf7c8aacbe653fc9e7c96d9381c9a573f0
            expected=5d27c746deda3da8b853c5ad6b550824c8046831579c94ed3bcbf5557178109e
            revised=(0 16 16 1)
        elif [[ $5 == fade ]]; then
            verify "$vendor" f65700d90d2768dea0cea02dfcb5aad3c4bfe6cfb8769af17dbf1c36218ed5d9
            expected=80967006bcbb9033094390071e2df69d9bd724560fbbcc75af963d8e75b29011
            revised=(0 16 16 1)
        else
            verify "$vendor" 7363002055f17719f7910730f9f2fa7e9aa66516dc7f9c82384eff8db28853d0
            expected=cb97f052dfd9788a889eb9bd28c6f0bcc8adbe567c0198f41209b4f8c9f1c396
            revised=(0 84 50 1)
        fi
        ;;
    *) echo "Unknown VM overlay" >&2; exit 2 ;;
esac
mkdir -m 700 -- "$4"
cd -- "$4"
aapt2 dump resources "$apk" >target.txt
grep -F "Package name=$target " target.txt
if [[ $name == launch ]]; then
    for i in 0 1 2 3; do
        grep -A1 -F "resource 0x7f0b00f$i integer/starting_window_${fields[i]}" target.txt |
            grep -Fx "      () ${defaults[i]}"
    done
elif [[ $name == motion ]]; then
    grep -A1 -F "resource 0x7f050001 fraction/def_window_animation_scale" target.txt | grep -Fx "      () 1.000000%"
    grep -A1 -F "resource 0x7f050002 fraction/def_window_transition_scale" target.txt | grep -Fx "      () 1.000000%"
else
    grep -A1 -F "resource $id bool/$entry" target.txt | grep -Fx "      () $previous"
fi
mkdir -p res/values
cat >AndroidManifest.xml <<XML
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="org.j72t.vm.$name" android:versionCode="1">
    <uses-sdk android:minSdkVersion="36" android:targetSdkVersion="36"/>
    <overlay android:targetPackage="$target" android:isStatic="true" android:priority="11"/>
    <application android:hasCode="false"/>
</manifest>
XML
if [[ $name == launch ]]; then
    {
        echo '<resources>'
        for i in 0 1 2 3; do
            printf '    <integer name="starting_window_%s">%s</integer>\n' "${fields[i]}" "${revised[i]}"
        done
        echo '</resources>'
    } >res/values/config.xml
elif [[ $name == motion ]]; then
    cat >res/values/config.xml <<'XML'
<resources>
    <fraction name="def_window_animation_scale">50%</fraction>
    <fraction name="def_window_transition_scale">50%</fraction>
</resources>
XML
else
    printf '<resources><bool name="%s">%s</bool></resources>\n' "$entry" "$value" >res/values/config.xml
fi
aapt2 compile --dir res -o res.zip
aapt2 link --manifest AndroidManifest.xml -I "$a/prebuilts/sdk/36/public/android.jar" \
    --no-resource-deduping --no-resource-removal -o unsigned.apk res.zip
key=$a/build/make/target/product/security/platform
sign=(java -jar "$a/prebuilts/sdk/tools/linux/lib/apksigner.jar")
"${sign[@]}" sign --key "$key.pk8" --cert "$key.x509.pem" --v1-signing-enabled false \
    --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
    --out "$file" unsigned.apk
"${sign[@]}" verify --print-certs "$file" |
    grep -Fx 'Signer #1 certificate SHA-256 digest: c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'
aapt2 dump resources "$file" >overlay.txt
if [[ $name == launch ]]; then
    [[ $(grep -c '    resource ' overlay.txt) == 4 ]]
    for i in 0 1 2 3; do
        grep -A1 -F "integer/starting_window_${fields[i]}" overlay.txt | grep -Fx "      () ${revised[i]}"
    done
elif [[ $name == motion ]]; then
    [[ $(grep -c '    resource ' overlay.txt) == 2 ]]
    for entry in def_window_animation_scale def_window_transition_scale; do
        grep -A1 -F "fraction/$entry" overlay.txt | grep -Fx "      () 0.500000%"
    done
else
    [[ $(grep -c '    resource ' overlay.txt) == 1 ]]
    grep -A1 -F "bool/$entry" overlay.txt | grep -Fx "      () $value"
fi
epoch=$(debugfs -R 'cat /build.prop' "$vendor" | sed -n 's/^ro\.vendor\.build\.date\.utc=//p')
[[ $epoch =~ ^[1-9][0-9]{8,9}$ ]]
export E2FSPROGS_FAKE_TIME=$epoch
cp -- "$vendor" vm-vendor.img
chmod u+w vm-vendor.img
printf 'u:object_r:vendor_overlay_file:s0\0' > label
write_fs() { debugfs -w -R "$1" vm-vendor.img; }
read_fs() { debugfs -R "$1" vm-vendor.img; }
metadata() {
    local path=$1 mode=$2 field
    write_fs "sif $path mode $mode"
    for field in uid gid; do write_fs "sif $path $field 0"; done
    for field in atime mtime ctime crtime; do write_fs "sif $path $field @$epoch"; done
    write_fs "ea_set -f label $path security.selinux"
    read_fs "ea_get -f /dev/stdout $path security.selinux" | cmp - label
}
if [[ $5 == fade || $5 == fade-only ]]; then
    verify "$file" 24a9147897c903f7b5c5ba76a6c45f251eae650b2ea37c21cac52e8fbb7c1a06
    python3 -IB - "$boot" "$file" <<'PY'
from pathlib import Path
import runpy
import sys
tools = runpy.run_path(str(Path(sys.argv[1])/"prepare-h4-mapper-vm.py"))
tools["replace"](Path("vm-vendor.img"), "/overlay/J72tVmLaunch.apk",
                 "5e9fd1c4a5ea90548f5c3ec975c909e55eac7400e573c7e782ee8734e68905f4",
                 Path(sys.argv[2]).read_bytes(), b"u:object_r:vendor_overlay_file:s0", same_blocks=True)
PY
elif [[ $5 == bluetooth ]]; then
    write_fs 'mkdir /overlay'
else
    read_fs 'stat /overlay/J72tVmBluetoothDefaults.apk' | grep -F 'Type: regular'
fi
if [[ $5 != fade && $5 != fade-only ]]; then
    write_fs "write $file /overlay/$file"
    metadata /overlay 040755
    metadata "/overlay/$file" 0100644
fi
read_fs "cat /overlay/$file" | cmp - "$file"
e2fsck -fn vm-vendor.img
verify vm-vendor.img "$expected"
sha256sum "$file" vm-vendor.img
