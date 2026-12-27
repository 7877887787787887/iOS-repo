#!/usr/bin/env bash
# Apply the AOSP J72t null check to this local Android development build only.
set -euo pipefail
umask 077
[[ $# == 3 ]] || { echo "Usage: $0 AOSP SYSTEM_IMG NEW_DIR" >&2; exit 2; }
a=$(realpath -e "$1")
img=$(realpath -e "$2")
src=$(realpath -e "$(dirname "$0")")
mkdir "$3"
cd "$3"
export PATH="$a/prebuilts/jdk/jdk21/linux-x86/bin:$a/prebuilts/sdk/tools/linux/bin:/usr/sbin:/usr/bin:/bin"
export TZ=UTC
[[ -f "$img" ]]
echo "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae  $img" | sha256sum -c -
debugfs -R 'cat /system_ext/priv-app/Settings/Settings.apk' "$img" >original.apk
echo "6abe4a35a6b03493ffc017a7199b278438ed770590b226633fe3f9aa44304f4e  original.apk" | sha256sum -c -
sign=(java -jar "$a/prebuilts/sdk/tools/linux/lib/apksigner.jar")
check_dev_cert() {
    "${sign[@]}" verify --print-certs "$1" |
        grep -Fx 'Signer #1 certificate SHA-256 digest: c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8'
}
check_dev_cert original.apk
lib=$a/prebuilts/cmdline-tools/tools/lib/external
cp=$lib/com/android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar
cp+=:$lib/com/google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar
unzip -p original.apk classes.dex >classes.dex
javac -d . -cp "$cp" "$src/GuardHearingAid.java"
java -cp ".:$cp" GuardHearingAid
echo '082713d9627186d5624a32c50733b7f9b4d71e7d30b65fdbfa77a94d9fc7f7f2  guarded.dex' | sha256sum -c -
dexdump -d guarded.dex | awk '
  /^  Class descriptor/ { a=index($0,"/AccessibilitySettings;") > 0 }
  a && /name +: .onAttach./ { i=23 }
  i-->0 && /000b: if-eqz v1, 0014|0014: return-void/ { n++ }
  END { exit !(n==2) }'
python3 - <<'PY'
from pathlib import Path
import zipfile
with zipfile.ZipFile("original.apk") as src, zipfile.ZipFile("raw.apk","x") as dest:
    for item in src.infolist():
        name = item.filename
        if name in ("META-INF/CERT.RSA","META-INF/CERT.SF","META-INF/MANIFEST.MF"):
            continue
        data = Path("guarded.dex").read_bytes() if name == "classes.dex" else src.read(item)
        item.extra = b""
        dest.writestr(item, data)
PY
zipalign -f -P 16 4 raw.apk aligned.apk
key=$a/build/make/target/product/security/platform
"${sign[@]}" sign --key "$key.pk8" --cert "$key.x509.pem" --v1-signing-enabled false \
    --v2-signing-enabled true --v3-signing-enabled false --v4-signing-enabled false \
    --out Settings.apk aligned.apk
check_dev_cert Settings.apk
zipalign -c -P 16 4 Settings.apk
sha256sum Settings.apk
