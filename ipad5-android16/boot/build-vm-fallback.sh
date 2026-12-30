#!/usr/bin/env bash
# Resource-only overlay for the temporary Android Settings home activity.
set -euo pipefail
umask 077
[[ $# == 3 || ($# == 5 && $4 == --static-progress) ]] || { echo "Usage: $0 AOSP SETTINGS_APK NEW_DIR [--static-progress FRAMEWORK_RES_APK]" >&2; exit 2; }
a=$(realpath -e "$1")
apk=$(realpath -e "$2")
framework="$a/prebuilts/sdk/36/public/android.jar"
if [[ $# == 5 ]]; then
    framework=$(realpath -e "$5")
    [[ $(sha256sum < "$framework" | cut -d ' ' -f1) == b7f26f2c1e0b3833bcc51dc1f4fb02d843a52e5177b6adc29e8353adc267bff4 ]]
fi
mkdir "$3"
cd "$3"
export PATH="$a/prebuilts/jdk/jdk21/linux-x86/bin:$a/prebuilts/sdk/tools/linux/bin:/usr/bin:/bin"
export TZ=UTC
# Both pinned Settings builds use the same platform signer and resource ID.
case $(sha256sum < "$apk" | cut -d ' ' -f1) in
    ff7b3dc7d81286f29fac08a8899aa45f5a71a2357b6867f44c6cd4283329444a) echo "Guarded Settings" ;;
    6abe4a35a6b03493ffc017a7199b278438ed770590b226633fe3f9aa44304f4e) echo "Packaged Settings" ;;
    *) echo "Unknown Settings APK" >&2; exit 2 ;;
esac
aapt2 dump resources "$apk" >target.txt
grep -F '0x7f150183 style/FallbackHome' target.txt
cat >AndroidManifest.xml <<'XML'
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="org.j72t.vm.fallback" android:versionCode="1">
    <uses-sdk android:minSdkVersion="36" android:targetSdkVersion="36"/>
    <overlay android:targetPackage="com.android.settings" android:isStatic="true" android:priority="12"/>
    <application android:hasCode="false"/>
</manifest>
XML
if [[ $# == 5 ]]; then
    # Keep Android's localized startup title, dimming and layout. Drop only
    # the continuously animated progress bar while software rendering.
    grep -F '0x7f0d00d8 layout/fallback_home_finishing_boot' target.txt
    layout=layout/fallback_home_finishing_boot.xml
    source_xml="$a/packages/apps/Settings/res/$layout"
    [[ $(sha256sum < "$source_xml" | cut -d ' ' -f1) == 68880a27f3cbb9d612ac2f072977d4fc10c77d5a883f6e0d0c79c1031f7956ac ]]
    mkdir -p res/layout
    sed '/<ProgressBar/,/\/>/d' "$source_xml" >"res/$layout"
else
    mkdir -p res/values
    cat >res/values/theme.xml <<'XML'
<resources>
    <style name="FallbackHome" parent="@android:style/Theme.DeviceDefault.NoActionBar">
        <item name="android:windowBackground">#10141b</item>
        <item name="android:colorBackgroundCacheHint">@null</item>
        <item name="android:windowShowWallpaper">false</item>
        <item name="android:windowNoTitle">true</item>
        <item name="android:windowTranslucentStatus">false</item>
        <item name="android:windowTranslucentNavigation">false</item>
        <item name="android:windowDrawsSystemBarBackgrounds">true</item>
        <item name="android:statusBarColor">#00000000</item>
        <item name="android:navigationBarColor">#00000000</item>
    </style>
</resources>
XML
fi
aapt2 compile --dir res -o compiled.zip
aapt2 link --manifest AndroidManifest.xml -I "$framework" \
    --no-resource-deduping --no-resource-removal -o unsigned.apk compiled.zip
key=$a/build/make/target/product/security/platform
sign=(java -jar "$a/prebuilts/sdk/tools/linux/lib/apksigner.jar")
overlay=J72tVmfallback.apk
"${sign[@]}" sign --key "$key.pk8" --cert "$key.x509.pem" --v1-signing-enabled false \
    --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
    --out "$overlay" unsigned.apk
for file in "$apk" "$overlay"; do
    "${sign[@]}" verify --print-certs "$file" |
        grep -Fx 'Signer #1 certificate SHA-256 digest: c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'
done
aapt2 dump resources "$overlay" >overlay.txt
if [[ $# == 5 ]]; then
    grep -F 'layout/fallback_home_finishing_boot' overlay.txt
    aapt2 dump xmltree "$overlay" --file "res/$layout" >tree.txt
    grep -F 'E: TextView' tree.txt
    grep -F 'android:text(0x0101014f)=@0x01040151' tree.txt
    if grep -q ProgressBar tree.txt; then exit 1; fi
    [[ $(sha256sum < "$overlay" | cut -d ' ' -f1) == 49ab44e8c0d7a3dbc288123c2e7b3242e249ae3b915bb6d64a201031bbf7c4c5 ]]
else
    grep -F '0x01010292=false' overlay.txt
    grep -F '0x01010054=#ff10141b' overlay.txt
    grep -F 'style/FallbackHome' overlay.txt
fi
[[ $(grep -c '    resource ' overlay.txt) == 1 ]]
sha256sum "$overlay"
