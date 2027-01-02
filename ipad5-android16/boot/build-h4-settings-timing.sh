#!/usr/bin/env bash
# Prepare a private VM experiment using a copy of the project's signed development Settings APK.
set -euo pipefail
umask 077
layout=0
pointer=0
export J72_VIEWS=0
if [[ $# == 4 && $4 == --views ]]; then
    J72_VIEWS=1
elif [[ $# == 4 && ( $4 == --layout || $4 == --pointer ) ]]; then
    if [[ $4 == --pointer ]]; then pointer=1; fi
    layout=1
    J72_VIEWS=1
elif [[ $# != 3 ]]; then
    exit 2
fi
a=$(realpath -e "$1")
image=$(realpath -e "$2")
src=$(dirname "$(realpath -e "$0")")
mkdir "$3"
cd "$3"
export TZ=UTC
export PATH="$a/prebuilts/jdk/jdk21/linux-x86/bin:$a/prebuilts/sdk/tools/linux/bin:/usr/sbin:/usr/bin:/bin"
echo "49fc096991deee54b9dbeea593fa2df76c930eb57c8c70d22639ed8518c7b690  $image" |sha256sum -c -
debugfs -R 'cat /system/system_ext/priv-app/Settings/Settings.apk' "$image" > original.apk
echo '9abb0d38bfae9ec4317ea15dd569113ebb0bdeccf50220b2650d0650335a8130  original.apk'|sha256sum -c -
sign=(java -jar "$a/prebuilts/sdk/tools/linux/lib/apksigner.jar")
check_signer() {
    "${sign[@]}" verify --print-certs "$1" |
        grep -Fx 'Signer #1 certificate SHA-256 digest: c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'
}
check_signer original.apk
lib=$a/prebuilts/cmdline-tools/tools/lib/external
cp=$lib/com/android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar
cp+=:$lib/com/google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar
unzip -p original.apk classes2.dex >classes2.dex
if [[ $layout == 1 ]]; then
    sdk="$a/prebuilts/sdk/current/androidx/m2repository/androidx"
    jar="$a/prebuilts/sdk/36/public/android.jar"
    unzip -p "$sdk/recyclerview/recyclerview/1.5.0-alpha01/recyclerview-1.5.0-alpha01.aar" classes.jar >rv.jar
    unzip -p "$sdk/core/core/1.16.0-beta01/core-1.16.0-beta01.aar" classes.jar >core.jar
    unzip -p "$sdk/customview/customview/1.2.0-alpha03/customview-1.2.0-alpha03.aar" classes.jar >custom.jar
    mkdir -p helper
    list="$src/J72HomeList.java"
    if [[ $pointer == 1 ]]; then
        # Keep the layout-only build byte-identical. Limit immediate dispatch
        # to the attached Settings homepage that passed all row checks.
        python3 -IB - "$list" <<'PY'
from pathlib import Path
import sys
text = Path(sys.argv[1]).read_text()
anchor = '        Log.i("J72HomeList", "decision " + reason);'
if text.count(anchor) != 1:
    raise ValueError("Missing unique first layout marker")
hook = """        if (reason == 0) {
            ((View) v).requestUnbufferedDispatch(android.view.InputDevice.SOURCE_CLASS_POINTER);
            Log.i("J72Pointer", "unbuffered");
        }
"""
Path("J72HomeList.java").write_text(text.replace(anchor, hook + anchor))
PY
        list=J72HomeList.java
    fi
    javac -Xlint:none -source 8 -target 8 -bootclasspath "$jar" -cp rv.jar:core.jar:custom.jar -d helper "$list"
    java -cp "$a/prebuilts/sdk/tools/linux/lib/d8.jar" com.android.tools.r8.D8 --min-api 34 --lib "$jar" --classpath rv.jar --classpath core.jar --classpath custom.jar --output helper helper/androidx/recyclerview/widget/J72HomeList.class
    if [[ $pointer == 1 ]]; then
        echo '81af5d4de1ca1752958d115a5f92715ef5fd1fe2ccebcc6c701a5f408a55663c  helper/classes.dex' |sha256sum -c -
    else
        echo 'dfefbfe27ff15e20acbdcf7c79ca2665b3766ae100e2ed9ee263d6a3d81655fc  helper/classes.dex' |sha256sum -c -
    fi
    unzip -p original.apk classes.dex >classes.dex
    javac -cp "$cp" -d . "$src/SettingsLayout.java"
    java -cp ".:$cp" SettingsLayout classes.dex views.dex
    java -cp ".:$cp" SettingsLayout classes2.dex probe.dex helper/classes.dex classes.dex
    echo 'f6b991e02750a7d39fbbf1079fe5e758d4d5f59af1ec1da53501f70fd541e3c1  views.dex' |sha256sum -c -
    if [[ $pointer == 1 ]]; then
        echo '6c241e46dce718d8cf9d21d1a4efc6e4d0237997b69709c48e00b183879d5c30  probe.dex' |sha256sum -c -
    else
        echo 'c4b3f53de0d1412c47a42bfa2c295a61ad66af7085048d73cef2d9be2b8d8045  probe.dex' |sha256sum -c -
    fi
else
    javac -cp "$cp" -d . "$src/SettingsTiming.java"
    java -cp ".:$cp" SettingsTiming classes2.dex probe.dex
    echo 'f5d00097824b0dab2ce3742714fb3680172913c0d6027ebca7054532c5c091b5  probe.dex'|sha256sum -c -
    if [[ $J72_VIEWS == 1 ]]; then
        unzip -p original.apk classes.dex >classes.dex
        java -cp ".:$cp" SettingsTiming classes.dex views.dex --views
        echo 'ceee051fd633a80799576a5928f643c89d5390fb57c25b9eecfcb2f29ed0d873  views.dex' |sha256sum -c -
    fi
fi
python3 -IB - <<'PY'
from pathlib import Path
import os, zipfile
probes = {'classes2.dex': 'probe.dex'}
if os.environ['J72_VIEWS'] == '1':
    probes['classes.dex'] = 'views.dex'
with zipfile.ZipFile('original.apk') as src, zipfile.ZipFile('raw.apk','x') as dest:
    for item in src.infolist():
        name = item.filename
        if name in ("META-INF/CERT.RSA","META-INF/CERT.SF","META-INF/MANIFEST.MF"):
            continue
        data = Path(probes[name]).read_bytes() if name in probes else src.read(item)
        item.extra = b''
        dest.writestr(item,data)
PY
zipalign -P 16 4 raw.apk aligned.apk
key=$a/build/make/target/product/security/platform
"${sign[@]}" sign --key "$key.pk8" --cert "$key.x509.pem" --v1-signing-enabled false \
    --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
    --out Settings.apk aligned.apk
check_signer Settings.apk
zipalign -c -P 16 4 Settings.apk
python3 -IB - <<'PY'
from pathlib import Path
import os, zipfile
probes = {'classes2.dex': 'probe.dex'}
if os.environ['J72_VIEWS'] == '1':
    probes['classes.dex'] = 'views.dex'
with zipfile.ZipFile('original.apk') as src, zipfile.ZipFile('Settings.apk') as out:
    files = set(src.namelist()) - {'META-INF/CERT.RSA','META-INF/CERT.SF','META-INF/MANIFEST.MF'}
    if set(out.namelist()) != files or len(out.namelist()) != len(files):
        raise ValueError('Unexpected APK entries')
    for name in files:
        expected = Path(probes[name]).read_bytes() if name in probes else src.read(name)
        if out.read(name) != expected:
            raise ValueError('APK mismatch in '+name)
PY
if [[ $layout == 1 ]]; then
    if [[ $pointer == 1 ]]; then
        echo '333191ec2e0ef8382ba551dfd7fa05cbebdc5b8adcc41139e8812d8739f30f5c  Settings.apk' |sha256sum -c -
    else
        echo '1d8bd8f2bf2e8a712695cd2793dcc6b4b35472875cbdc316f87daae912844696  Settings.apk' |sha256sum -c -
    fi
elif [[ $J72_VIEWS == 1 ]]; then
    echo '5554390350071f29e75992ad6f7a752ff03f31fd8dbd6c00a0dd481c2ae3cd5c  Settings.apk' |sha256sum -c -
else
    echo 'd7a47c8759d3cdca093ba0f55fa7b6123c76107cbeaa8319ca74ee32e72de792  Settings.apk' |sha256sum -c -
fi
