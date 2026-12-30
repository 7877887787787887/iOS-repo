"""Test the AOSP software shadow mode on the private, disposable J72t H4 VM."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib

here = Path(__file__).resolve().parent
art = runpy.run_path(str(here / "h4-app-art.py"))
check, digest = art["check"], art["digest"]
NAME = "Launcher3QuickStep"
REL = "system_ext/priv-app/" + NAME
BASE = "d14a2f56b23f2bf43e317444fad004a58f81707b02af6b79573dd287a423549b"
CERT = "a40da80a59d170caa950cf15c18c454d47a39b26989d8b640ecd745ba71bf5dc"


def software_shadow(dex):
    # The bound AOSP build has no remaining Soong intermediates. Reproduce
    # BaseIconFactory.getWhiteShadowLayer's single mode change in this
    # exact build only. Keep every other call to createScaledBitmap intact.
    check(hashlib.sha256(dex).hexdigest() == "479528ea15951acb4bea184a4b640d38fea73acd5c4a880305da74ab880601d0",
          "Wrong Launcher3 code")
    data = bytearray(dex)
    offset = 0x2CEACC
    check(data[offset:offset+8] == bytes.fromhex("1241 6e30 af67 0301"), "Wrong shadow mode call")
    data[offset+1] = 0x21  # const/4 v1, MODE_WITH_SHADOW (2), previously MODE_HARDWARE_WITH_SHADOW (4)
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return bytes(data)


def make_apk(aosp, original, temp, dest):
    check(digest(original) == BASE, "Wrong H4 Launcher3QuickStep")
    source = aosp / "frameworks/libs/systemui/iconloaderlib/src/com/android/launcher3/icons/BaseIconFactory.java"
    check(digest(source) == "929da1e7b6225829330bafeeb53e243b1854ec2a1e9af8df02b9ddd21aac5e27",
          "Unexpected AOSP icon factory")
    tools = aosp / "prebuilts/sdk/tools/linux"
    java = aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java"
    signer = [java, "-jar", tools / "lib/apksigner.jar"]
    key = aosp / "build/make/target/product/security/testkey"
    def verify(apk):
        report = subprocess.check_output([*signer, "verify", "--print-certs", apk])
        check(b"Signer #1 certificate SHA-256 digest: " + CERT.encode() in report, "Expected AOSP test signer")
        subprocess.run([tools / "bin/zipalign", "-c", "4", apk], check=True)
    verify(original)
    unsigned, aligned = temp / "unsigned.apk", temp / "aligned.apk"
    signatures = {"META-INF/" + n for n in ("CERT.SF", "CERT.RSA", "MANIFEST.MF")}
    with zipfile.ZipFile(original) as old:
        with zipfile.ZipFile(unsigned, "x") as out:
            for item in old.infolist():
                if item.filename in signatures:
                    continue
                data = old.read(item)
                if item.filename == "classes.dex":
                    data = software_shadow(data)
                entry = zipfile.ZipInfo(item.filename, item.date_time)
                out.writestr(entry, data, compress_type=item.compress_type)
        subprocess.run([tools / "bin/zipalign", "4", unsigned, aligned], check=True)
        subprocess.run([*signer, "sign", "--key", key.with_suffix(".pk8"), "--cert", key.with_suffix(".x509.pem"),
                        "--v1-signer-name", "CERT", "--v4-signing-enabled", "false",
                        "--out", dest, aligned], check=True)
        verify(dest)
        with zipfile.ZipFile(dest) as new:
            check(set(new.namelist()) - signatures == set(old.namelist()) - signatures, "APK contents changed")
            for name in set(old.namelist()) - signatures:
                data = old.read(name)
                check(new.read(name) == (software_shadow(data) if name == "classes.dex" else data),
                      "Unexpected APK change")


def build(system, aosp, output):
    check(digest(system) == art["SYSTEM"] and not output.exists(), "Expected original H4 and new output")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Insufficient workspace")
    compiler = aosp / "prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64"
    api = runpy.run_path(str(here / "build-vm-settings-art.py"))
    audit = runpy.run_path(str(here / "audit-h4-package.py"))
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    with tempfile.TemporaryDirectory(dir="/dev/shm") as ram, tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(ram)
        stage = Path(tmp) / "bundle"
        audit["extract"](system, root / "source")
        sysroot = root / "source/system"
        src = sysroot / REL
        apk = Path(tmp) / (NAME + ".apk")
        make_apk(aosp, src / apk.name, Path(tmp), apk)
        for name in ("apex", "originals"):
            (root / name).mkdir()
        for path in sorted((sysroot / "apex").iterdir()):
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        ref = src / "oat/arm64" / (NAME + ".odex")
        api["compile_app"](compiler, sysroot, root / "apex", ref, apk, stage, REL)
        apk.rename(stage / apk.name)
        inventory(stage)
        stage.rename(output)
        print("PASS Launcher3 test APK, ARM64 speed code and VDEX")


FILES = {
    ".apk": (BASE, "fe8a644754782a36c4ef5e3992ea1f462c49b9493c7e4b13517c674b6b3e1bc9"),
    ".odex": ("6ad4e993428a0fea55d52d601dc657b3ef609af3ae226aecc5586178b078b7ef",
              "da997fd331897990ad62ed87ca0accd40a0dd9c994fb81e0b24464115a080a27"),
    ".vdex": ("98115487704c09513691bd1a3c3fa9e2a2a3c7a58e24d5433c58eae01fdfbb43",
              "70e3a36f560c1f534ba576b12361b3a4ec2de1f95ba966a1fcee28c9f83239ee"),
}


def inventory(folder):
    check(folder.is_absolute() and folder.is_dir() and not folder.is_symlink()
          and {p.name for p in folder.iterdir()} == {NAME + ext for ext in FILES}, "Wrong launcher bundle")
    result = {}
    for ext, (old, new) in FILES.items():
        path = folder / (NAME + ext)
        check(path.is_file() and not path.is_symlink(), "Expected a private launcher file")
        data = path.read_bytes()
        check(hashlib.sha256(data).hexdigest() == new, "Unexpected launcher " + ext)
        subdir = "/" if ext == ".apk" else "/oat/arm64/"
        result["/system/" + REL + subdir + path.name] = (old, data)
    return result


def stage(image, folder):
    art["check_copy"](image, art["SYSTEM"])
    for path, (old, data) in inventory(folder).items():
        art["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    updated = digest(image)
    check(updated == "78e02a56d8a9acbba2315753cda24edfb8d86df02e3c9b67465d97fa406cc81d",
          "Unexpected VM launcher image")
    return updated


if __name__ == "__main__":
    os.umask(0o077)
    build(*(Path(p).absolute() for p in sys.argv[1:]))
