#!/usr/bin/env bash
# Optional Android development overlay. Only affects defaults on fresh guest data.
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "Usage: $0 AOSP J72T_SYSTEM_IMG NEW_DIR" >&2; exit 2; }
a=$(realpath -e "$1")
img=$(realpath -e "$2")
[[ -f $img ]]
echo "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  $img" |sha256sum -c -
mkdir "$3"
cd "$3"
export PATH="$a/prebuilts/jdk/jdk21/linux-x86/bin:$a/prebuilts/sdk/tools/linux/bin:/usr/sbin:/usr/bin:/bin"
debugfs -R 'cat /system/priv-app/SettingsProvider/SettingsProvider.apk' "$img" >settings.apk
echo '81063a19f35cd1f39cd0e1016c58d9f24be8b6070888b957f44b39a104b79ce9  settings.apk'|sha256sum -c -
aapt2 dump resources settings.apk >target.txt
grep -F 'Package name=com.android.providers.settings ' target.txt
grep -F '0x7f050001 fraction/def_window_animation_scale' target.txt
grep -F '0x7f050002 fraction/def_window_transition_scale' target.txt
cat >AndroidManifest.xml <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
          package="org.j72t.vm.motion" android:versionCode="1">
    <uses-sdk android:minSdkVersion="36" android:targetSdkVersion="36"/>
    <overlay android:targetPackage="com.android.providers.settings"
             android:isStatic="true" android:priority="11"/>
    <application android:hasCode="false"/>
</manifest>
XML
mkdir -p res/values
cat >res/values/config.xml <<'XML'
<resources>
    <fraction name="def_window_animation_scale">0%</fraction>
    <fraction name="def_window_transition_scale">0%</fraction>
</resources>
XML
aapt2 compile --dir res -o motion.zip
aapt2 link --manifest AndroidManifest.xml -I "$a/prebuilts/sdk/36/public/android.jar" \
    --no-resource-deduping --no-resource-removal -o unsigned.apk motion.zip
key=$a/build/make/target/product/security/testkey
sign=(java -jar "$a/prebuilts/sdk/tools/linux/lib/apksigner.jar")
apk=J72tVmmotion.apk
"${sign[@]}" sign --key "$key.pk8" --cert "$key.x509.pem" --v1-signing-enabled false \
    --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
    --out "$apk" unsigned.apk
"${sign[@]}" verify "$apk"
aapt2 dump resources "$apk" >overlay.txt
[[ $(grep -cF '() 0.000000%' overlay.txt) == 2 ]]
sha256sum "$apk"
