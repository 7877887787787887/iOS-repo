"""Test software Canvas in the two pinned H4 apps on a disposable VM copy."""
import hashlib
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile
import zipfile

here = Path(__file__).resolve().parent
tablet = runpy.run_path(str(here / "h4-tablet-style.py"))
base = tablet["base"]
art = tablet["art"]
check, digest = base["check"], base["digest"]
platform = "c8a2e9bccf597c2fb6dc66bee293fc13f2fc47ec77bc6b2b0d52c11f51192ab8"
originals = {
    "Settings": ("/system/system_ext/priv-app/Settings/Settings.apk",
                 "6abe4a35a6b03493ffc017a7199b278438ed770590b226633fe3f9aa44304f4e"),
    "DocumentsUI": ("/system/priv-app/DocumentsUI/DocumentsUI.apk",
                    "3b7ff959c67d85b2e95f653c2e4a82c6a2617153f66d4b3ae6266f270d19e1a3"),
}


def manifest(name, data):
    # Offsets below are for exactly the two binary manifests in the bound image.
    # Independently compare aapt's entire decoded tree after signing.
    pin = hashlib.sha256(data).hexdigest()
    if name == "Settings":
        check(pin == "768651c9ee738def2e340174ab1937f4927a1ac7ec11c18453834d0d3112f2d3",
              "Unknown Settings manifest")
        start = 142232 + 36 + 6 * 20
        check(data[start:start+20] == struct.pack("<IIIHBBI", 1246, 37, 0xffffffff, 8, 0, 18, 0xffffffff),
              "Expected typed hardwareAccelerated flag")
        return data[:start+16] + bytes(4) + data[start+20:]
    check(name == "DocumentsUI" and pin == "d1904aa2f3f077045845f08033ee553f332583480d8578346e501350e3547130",
          "Unknown Files manifest")
    # Append a UTF-16 string so existing references retain their indices.
    # Expand the sparse XML resource map with NO_ENTRY (0) for non-attributes.
    # Insert the application attribute in ascending Android resource ID order.
    pool = bytearray(data[8:8064])
    word = "hardwareAccelerated"
    pool[544:544] = struct.pack("<I", 8056 - 544)
    pool += struct.pack("<H", len(word)) + word.encode("utf-16le") + bytes(2)
    pool += bytes(-len(pool) % 4)
    struct.pack_into("<II", pool, 4, len(pool), 130)
    struct.pack_into("<I", pool, 20, 548)
    ids = bytearray(data[8064:8212]) + bytes(4 * (129 - 35)) + struct.pack("<I", 0x010102d3)
    struct.pack_into("<I", ids, 4, len(ids))
    app = bytearray(data[10052:10308])
    pos = 36 + 5 * 20
    app[pos:pos] = struct.pack("<IIIHBBI", 114, 129, 0xffffffff, 8, 0, 18, 0)
    struct.pack_into("<I", app, 4, len(app))
    struct.pack_into("<H", app, 28, 12)
    changed = bytearray(data[:8]) + pool + ids + data[8212:10052] + app + data[10308:]
    struct.pack_into("<I", changed, 4, len(changed))
    return changed


pins = {"Settings": "9abb0d38bfae9ec4317ea15dd569113ebb0bdeccf50220b2650d0650335a8130",
        "DocumentsUI": "6f5f81b96857bda88ce32b8a927e9be5fdfaf0d104d71fd3c1c5f3b1fedfecff"}
SYSTEM = "f3fa124477a43c4777e66cadc926459d94a501812efd1139a0aaabcf47c68379"


def inventory(folder):
    check(folder.is_absolute() and folder.is_dir() and not folder.is_symlink()
          and {p.name for p in folder.iterdir()} == {n + ".apk" for n in pins}, "Wrong Canvas app bundle")
    files = {}
    for name, pin in pins.items():
        apk = folder / (name + ".apk")
        check(apk.is_file() and not apk.is_symlink() and apk.stat().st_size < 90 << 20,
              "Expected a regular " + name + " APK")
        data = apk.read_bytes()
        check(hashlib.sha256(data).hexdigest() == pin, "Unexpected " + name + " APK")
        files[name] = data
    return files


PINCH_SYSTEM = "df6b17e5b99fe026fd8192ef5f268e2dcadac022663f9cbba25684043c5f546b"


def stage(image, folder, *, pinch=False):
    art["check_copy"](image, tablet["PINCH_SYSTEM" if pinch else "CANVAS_SYSTEM"])
    expected = PINCH_SYSTEM if pinch else SYSTEM
    for name, data in inventory(folder).items():
        path, old = originals[name]
        art["images"]["update"](image, path, "system_file", old, lambda _, data=data: data)
    check(digest(image) == expected, "Unexpected Canvas application image")
    return expected


def build(image, aosp, output):
    check(digest(image) == art["SYSTEM"] and not output.exists(), "Expected original H4 and new output")
    aapt = aosp / "prebuilts/sdk/tools/linux/bin/aapt"
    def xml(path):
        return subprocess.check_output([aapt, "dump", "xmltree", path, "AndroidManifest.xml"])
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "bundle"
        stage.mkdir()
        for name, (path, old) in originals.items():
            work = Path(tmp) / name
            work.mkdir()
            src = work / (name + ".apk")
            dest = stage / src.name
            with src.open("xb") as out:
                subprocess.run(["debugfs", "-R", "cat " + path, image], stdout=out, check=True)
            check(digest(src) == old, "Wrong " + name)
            with zipfile.ZipFile(src) as z:
                edits = {"AndroidManifest.xml": manifest(name, z.read("AndroidManifest.xml"))}
            base["repack"](aosp, src, work, dest, edits, "platform", platform)
            flag = b"      A: android:hardwareAccelerated(0x010102d3)=(type 0x12)"
            before = xml(src)
            needle = flag + b"0xffffffff\n" if name == "Settings" else b""
            rtl = b"      A: android:supportsRtl("
            check(before.count(needle + rtl) == 1 and
                  before.replace(needle + rtl, flag + b"0x0\n" + rtl) == xml(dest),
                  "Unexpected decoded XML change")
            print("Verified", name, digest(dest), flush=True)
        inventory(stage)
        stage.rename(output)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit("Expected SYSTEM AOSP NEW_DIR")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
