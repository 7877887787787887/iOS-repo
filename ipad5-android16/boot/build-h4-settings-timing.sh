#!/usr/bin/env bash
# Prepare a trace-only copy of the project's signed development Settings APK.
set -euo pipefail
umask 077
test "$#" = 3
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
javac -cp "$cp" -d . "$src/SettingsTiming.java"
java -cp ".:$cp" SettingsTiming classes2.dex probe.dex
echo 'f5d00097824b0dab2ce3742714fb3680172913c0d6027ebca7054532c5c091b5  probe.dex'|sha256sum -c -
python3 -IB - <<'PY'
from pathlib import Path
import zipfile
with zipfile.ZipFile('original.apk') as src, zipfile.ZipFile('raw.apk','x') as dest:
    for item in src.infolist():
        name = item.filename
        if name in ("META-INF/CERT.RSA","META-INF/CERT.SF","META-INF/MANIFEST.MF"):
            continue
        data = Path('probe.dex').read_bytes() if name == 'classes2.dex' else src.read(item)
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
import zipfile
with zipfile.ZipFile('original.apk') as src, zipfile.ZipFile('Settings.apk') as out:
    files = set(src.namelist()) - {'META-INF/CERT.RSA','META-INF/CERT.SF','META-INF/MANIFEST.MF'}
    if set(out.namelist()) != files or len(out.namelist()) != len(files):
        raise ValueError('Unexpected APK entries')
    for name in files:
        expected = Path('probe.dex').read_bytes() if name == 'classes2.dex' else src.read(name)
        if out.read(name) != expected:
            raise ValueError('APK mismatch in '+name)
PY
echo 'd7a47c8759d3cdca093ba0f55fa7b6123c76107cbeaa8319ca74ee32e72de792  Settings.apk' |sha256sum -c -
