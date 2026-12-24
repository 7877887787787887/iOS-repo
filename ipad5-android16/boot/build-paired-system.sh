#!/usr/bin/env bash
# Run in the AOSP tree. Keep this local image private to the paired Pi.
set -euo pipefail
umask 077
pub=$(realpath "$1")
p=out-j72t/target/product/j72t-port
meta=$p/obj/PACKAGING/system_intermediates
export PATH="$PWD/out-j72t/host/linux-x86/bin:$PWD/prebuilts/build-tools/linux-x86/bin:$PATH"
out=$(mktemp -d "$p/paired-XXXXXXXX")
echo "$out"
cp -a --reflink=auto "$p/system" "$out/system"
if [[ $# == 2 ]]; then
    # Optional separately compiled second stage from the identical AOSP tree.
    readelf -h "$2" | grep -q AArch64
    install -m755 "$2" "$out/system/bin/init"
fi
python3 - "$pub" "$out/system" <<'PY'
from pathlib import Path
from base64 import b64decode
import sys
pub, system = map(Path,sys.argv[1:])
lines = pub.read_text("ascii").splitlines()
if len(lines) != 1:
    raise ValueError("Expected a single ADB public key")
key = lines[0].split()[0]
if len(b64decode(key,validate=True)) != 524:
    raise ValueError("Invalid Android public key format")
target = system / "product/etc/security/adb_keys"
target.parent.mkdir(parents=True,exist_ok=True)
with target.open("x") as f:
    f.write(key + " j72t-pi\n")
prop = system / "build.prop"
text = prop.read_text().splitlines()
if not {"ro.debuggable=1","ro.secure=1","ro.build.version.sdk=36"} <= set(text):
    raise ValueError("Expected Android 16 userdebug")
if any(s.startswith("ro.adb.secure=") for s in text):
    raise ValueError("Check existing ADB policy")
with prop.open("a") as f:
    f.write("\nro.adb.secure=1\n")
# No registered hwrng provider on J72t. Wait for the Linux random generator
# to initialize before seeding Android. Keep this local to the test image.
rc = system / "etc/init/prng_seeder.rc"
line = "service prng_seeder /system/bin/prng_seeder\n"
contents = rc.read_text()
if contents.count(line) != 1 or rc.is_symlink():
    raise ValueError("Unexpected PRNG seeder service")
rc.write_text(contents.replace(line, line.rstrip() + " --source /dev/random\n"))
# Match the reference software Gatekeeper instance to its existing HAL type.
ctx = system / "system_ext/etc/selinux/system_ext_service_contexts"
if ctx.is_symlink() or ctx.stat().st_size:
    raise ValueError("Inspect existing system_ext service contexts before merging")
ctx.write_text("android.hardware.security.sharedsecret.ISharedSecret/gatekeeper u:object_r:hal_gatekeeper_service:s0\n")
PY
{ cat "$meta/file_list.txt"; printf '\nproduct/etc/security/adb_keys\n'; } | sed '/^$/d' > "$out/files"
build_image --input-directory-filter-file "$out/files" "$out/system" "$meta/system_image_info.txt" "$out/system.img" "$out/system"
e2fsck -fn "$out/system.img"
sha256sum "$out/system.img"
