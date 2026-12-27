#!/usr/bin/env bash
# Resource-only overlay for the temporary Android Settings home activity.
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "Usage: $0 AOSP SETTINGS_APK NEW_DIR" >&2; exit 2; }
a=$(realpath -e "$1")
apk=$(realpath -e "$2")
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
aapt2 compile --dir res -o compiled.zip
aapt2 link --manifest AndroidManifest.xml -I "$a/prebuilts/sdk/36/public/android.jar" \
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
grep -F '0x01010292=false' overlay.txt
grep -F '0x01010054=#ff10141b' overlay.txt
[[ $(grep -c '    resource ' overlay.txt) == 1 ]]
grep -F 'style/FallbackHome' overlay.txt
sha256sum "$overlay"
