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


def software_shadow(dex, *, dot=False):
    # The bound AOSP build has no remaining Soong intermediates. Reproduce
    # BaseIconFactory.getWhiteShadowLayer's single mode change in this
    # exact build only. Keep every other call to createScaledBitmap intact.
    check(hashlib.sha256(dex).hexdigest() == "479528ea15951acb4bea184a4b640d38fea73acd5c4a880305da74ab880601d0",
          "Wrong Launcher3 code")
    data = bytearray(dex)
    offset = 0x2CEACC
    check(data[offset:offset+8] == bytes.fromhex("1241 6e30 af67 0301"), "Wrong shadow mode call")
    data[offset+1] = 0x21  # const/4 v1, MODE_WITH_SHADOW (2), previously MODE_HARDWARE_WITH_SHADOW (4)
    if dot:
        # Bound ShadowGenerator.Builder.createPill uses invoke-static with
        # (width, height, renderer). The adjacent AOSP software overload
        # accepts the same arguments and draws into an ARGB_8888 Canvas.
        offset = 0x2D4CF0
        check(data[offset:offset+6] == bytes.fromhex("7130 db67 1105"), "Wrong dot shadow call")
        data[offset+2] = 0xDC  # BitmapRenderer.createSoftwareBitmap, method 0x67dc
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return bytes(data)


def canvas_manifest(data):
    # The pinned AOSP Launcher3 APK declares android:hardwareAccelerated
    # once at application scope. Only change the typed boolean value.
    field = bytes.fromhex("9a000000 1f000000 ffffffff 08000012 ffffffff")
    check(hashlib.sha256(data).hexdigest() == "d7ea43e7dfd2e9535411de9ffd494be00b01b1b364bef0090eedee60b01437da"
          and data[15284:15304] == field and data.count(field) == 1, "Unknown Launcher3 manifest")
    return data[:15300] + bytes(4) + data[15304:]


def make_apk(aosp, original, temp, dest, *, style=None, cpu_icons=False, canvas=False):
    check(not canvas or cpu_icons, "Canvas test needs both software shadows")
    check(digest(original) == BASE, "Wrong H4 Launcher3QuickStep")
    source = aosp / "frameworks/libs/systemui/iconloaderlib/src/com/android/launcher3/icons/BaseIconFactory.java"
    check(digest(source) == "929da1e7b6225829330bafeeb53e243b1854ec2a1e9af8df02b9ddd21aac5e27",
          "Unexpected AOSP icon factory")
    if cpu_icons:
        check(style and digest(source.with_name("BitmapRenderer.java")) ==
              "60458da91185f87d6cc5dfdd7ddfbe51d0ff5762edb9e8a603a0c02307445144"
              and digest(source.with_name("ShadowGenerator.java")) ==
              "bb090d975101de3e4f7f5ab3302def83df1dd76ead37b2e06e2ca8817d0ccbd6",
              "Unexpected AOSP bitmap or shadow renderer")
    with zipfile.ZipFile(original) as old:
        edits = (style(aosp, old, temp) if style else
                 {"classes.dex": software_shadow(old.read("classes.dex"))})
        added = edits.keys() - set(old.namelist())
        check(not style or (added == {"classes2.dex"} and set(edits) == {
            "classes2.dex", "res/xml/device_profiles.xml", "res/xml/default_workspace_6x5.xml",
            "res/layout/search_container_workspace.xml", "res/layout/app_icon.xml",
            "res/layout/all_apps_icon.xml", "res/layout/all_apps_icon_twoline.xml",
            "res/layout/taskbar_app_icon.xml"}), "Unexpected style inputs")
        if cpu_icons:
            edits["classes.dex"] = software_shadow(old.read("classes.dex"), dot=True)
        if canvas:
            edits["AndroidManifest.xml"] = canvas_manifest(old.read("AndroidManifest.xml"))
    repack(aosp, original, temp, dest, edits, "testkey", CERT)


def repack(aosp, original, temp, dest, edits, key_name, cert):
    tools = aosp / "prebuilts/sdk/tools/linux"
    java = aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java"
    signer = [java, "-jar", tools / "lib/apksigner.jar"]
    key = aosp / "build/make/target/product/security" / key_name
    def verify(apk):
        report = subprocess.check_output([*signer, "verify", "--print-certs", apk])
        check(b"Signer #1 certificate SHA-256 digest: " + cert.encode() in report, "Expected AOSP test signer")
        subprocess.run([tools / "bin/zipalign", "-c", "4", apk], check=True)
    verify(original)
    unsigned, aligned = temp / "unsigned.apk", temp / "aligned.apk"
    signatures = {"META-INF/" + n for n in ("CERT.SF", "CERT.RSA", "MANIFEST.MF")}
    with zipfile.ZipFile(original) as old:
        added = edits.keys() - set(old.namelist())
        with zipfile.ZipFile(unsigned, "x") as out:
            for item in old.infolist():
                if item.filename in signatures:
                    continue
                data = edits.get(item.filename, old.read(item))
                entry = zipfile.ZipInfo(item.filename, item.date_time)
                out.writestr(entry, data, compress_type=item.compress_type)
            for name in sorted(added):
                out.writestr(zipfile.ZipInfo(name, (2009, 1, 1, 0, 0, 0)), edits[name])
        subprocess.run([tools / "bin/zipalign", "4", unsigned, aligned], check=True)
        subprocess.run([*signer, "sign", "--key", key.with_suffix(".pk8"), "--cert", key.with_suffix(".x509.pem"),
                        "--v1-signer-name", "CERT", "--v4-signing-enabled", "false",
                        "--out", dest, aligned], check=True)
        verify(dest)
        with zipfile.ZipFile(dest) as new:
            check(set(new.namelist()) - signatures == (set(old.namelist()) - signatures) | added, "APK contents changed")
            for name in set(new.namelist()) - signatures:
                check(new.read(name) == (edits[name] if name in edits else old.read(name)),
                      "Unexpected APK change")


def build(system, aosp, output, *, style=None, validate=None, cpu_icons=False, canvas=False):
    def prepare(original, temp, dest):
        make_apk(aosp, original, temp, dest, style=style, cpu_icons=cpu_icons, canvas=canvas)
    build_app(system, aosp, output, REL, prepare, validate or inventory)


def build_app(system, aosp, output, relative, prepare, validate):
    name = Path(relative).name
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
        src = sysroot / relative
        apk = Path(tmp) / (name + ".apk")
        prepare(src / apk.name, Path(tmp), apk)
        for subdir in ("apex", "originals"):
            (root / subdir).mkdir()
        for path in sorted((sysroot / "apex").iterdir()):
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        ref = src / "oat/arm64" / (name + ".odex")
        api["compile_app"](compiler, sysroot, root / "apex", ref, apk, stage, relative)
        apk.rename(stage / apk.name)
        validate(stage)
        stage.rename(output)
        print("PASS", name, "test APK, ARM64 speed code and VDEX")


FILES = {
    ".apk": (BASE, "fe8a644754782a36c4ef5e3992ea1f462c49b9493c7e4b13517c674b6b3e1bc9"),
    ".odex": ("6ad4e993428a0fea55d52d601dc657b3ef609af3ae226aecc5586178b078b7ef",
              "da997fd331897990ad62ed87ca0accd40a0dd9c994fb81e0b24464115a080a27"),
    ".vdex": ("98115487704c09513691bd1a3c3fa9e2a2a3c7a58e24d5433c58eae01fdfbb43",
              "70e3a36f560c1f534ba576b12361b3a4ec2de1f95ba966a1fcee28c9f83239ee"),
}


def inventory(folder, pins=FILES):
    check(folder.is_absolute() and folder.is_dir() and not folder.is_symlink()
          and {p.name for p in folder.iterdir()} == {NAME + ext for ext in FILES}, "Wrong launcher bundle")
    result = {}
    for ext, (old, new) in pins.items():
        path = folder / (NAME + ext)
        check(path.is_file() and not path.is_symlink(), "Expected a private launcher file")
        data = path.read_bytes()
        check(hashlib.sha256(data).hexdigest() == new, "Unexpected launcher " + ext)
        subdir = "/" if ext == ".apk" else "/oat/arm64/"
        result["/system/" + REL + subdir + path.name] = (old, data)
    return result


def stage(image, folder, pins=FILES, expected="78e02a56d8a9acbba2315753cda24edfb8d86df02e3c9b67465d97fa406cc81d"):
    art["check_copy"](image, art["SYSTEM"])
    for path, (old, data) in inventory(folder, pins).items():
        art["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    updated = digest(image)
    check(updated == expected,
          "Unexpected VM launcher image")
    return updated


if __name__ == "__main__":
    os.umask(0o077)
    build(*(Path(p).absolute() for p in sys.argv[1:]))
