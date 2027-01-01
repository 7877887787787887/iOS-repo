"""Build the H4 Canvas DeskClock APK, optionally with matching ARM64 ART files."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import struct
import subprocess
import tempfile
import zipfile

here = Path(__file__).resolve().parent
apps = runpy.run_path(str(here / "h4-app-canvas.py"))
base = apps["base"]
art, check, digest = base["art"], base["check"], base["digest"]
PATH = "/system/product/app/DeskClock/DeskClock.apk"
OLD = "18d671b48097e1d3a68a1bce22aa38c0e8c0deb67155332affbfff2798266141"
NEW = "5c3d4de07ef79dc45d0a7c8b01d815a253b73b746a8271e63799e172586f5831"
SYSTEM = "39db8fd28269704fe61275dd0d818245d065053519a929da6cd83879c9003db7"
COMBINED = "d65083ca07c7640a64a2ac7a2251898056381ded329c610909feacf9508bb0af"
SPEED = {"DeskClock.apk": NEW,
         "DeskClock.odex": "925c6bb05f1360519fa1b8d0a451c24e9b4000f53df66a7d45a7f0246c12e34b",
         "DeskClock.vdex": "6b73c635c56793a824490168885a104ca1115668af8686cd9c74327c713aa40e"}


def stage(image, apk, combined):
    original = runpy.run_path(str(here / "h4-audio-wake.py"))["SYSTEM"] if combined else apps["SYSTEM"]
    art["check_copy"](image, original)
    check(apk.is_absolute() and apk.is_file() and not apk.is_symlink() and apk.stat().st_size < 9 << 20,
          "Expected private DeskClock APK")
    data = apk.read_bytes()
    check(hashlib.sha256(data).hexdigest() == NEW, "Unexpected DeskClock APK")
    art["images"]["update"](image, PATH, "system_file", OLD, lambda _: data)
    expected = COMBINED if combined else SYSTEM
    check(digest(image) == expected, "Unexpected H4 Clock image")
    print("VM DeskClock main activity software Canvas verified")
    return expected


def manifest(data):
    check(hashlib.sha256(data).hexdigest() == "d010efc820f057e1da736e6329fbca1e19c335424db7799fe43c92a397f1d88d",
          "Unknown H4 DeskClock manifest")
    # Preserve existing string IDs, append a resource mapping and add a single
    # typed boolean to DeskClock. Leave alarms, timers and other activities alone.
    pool = bytearray(data[8:8996])
    word = "hardwareAccelerated"
    pool[608:608] = struct.pack("<I", len(pool) - 608)
    pool += struct.pack("<H", len(word)) + word.encode("utf-16le") + bytes(2)
    pool += bytes(-len(pool) % 4)
    struct.pack_into("<II", pool, 4, len(pool), 146)
    struct.pack_into("<I", pool, 20, 612)
    ids = bytearray(data[8996:9156]) + bytes(4 * (145 - 38)) + struct.pack("<I", 0x010102d3)
    struct.pack_into("<I", ids, 4, len(ids))
    activity = bytearray(data[10872:11008])
    activity += struct.pack("<IIIHBBI", 129, 145, 0xffffffff, 8, 0, 18, 0)
    struct.pack_into("<I", activity, 4, len(activity))
    struct.pack_into("<H", activity, 28, 6)
    changed = bytearray(data[:8]) + pool + ids + data[9156:10872] + activity + data[11008:]
    struct.pack_into("<I", changed, 4, len(changed))
    return changed


def build(image, aosp, output):
    check(digest(image) == art["SYSTEM"] and not os.path.lexists(output), "Expected original H4 and new output")
    aapt = aosp / "prebuilts/sdk/tools/linux/bin/aapt"

    def xml(path):
        return subprocess.check_output([aapt, "dump", "xmltree", path, "AndroidManifest.xml"])

    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        work = Path(tmp)
        src = work / "DeskClock.apk"
        dest = work / "canvas.apk"
        with src.open("xb") as out:
            subprocess.run(["debugfs", "-R", "cat " + PATH, image], stdout=out, check=True)
        check(digest(src) == OLD, "Wrong DeskClock")
        with zipfile.ZipFile(src) as z:
            edits = {"AndroidManifest.xml": manifest(z.read("AndroidManifest.xml"))}
        base["repack"](aosp, src, work, dest, edits, "testkey", base["CERT"])
        before = xml(src)
        target = b"        E: intent-filter (line=68)\n"
        flag = b"        A: android:hardwareAccelerated(0x010102d3)=(type 0x12)0x0\n"
        check(before.count(target) == 1 and before.replace(target, flag + target) == xml(dest),
              "Unexpected decoded DeskClock XML change")
        check(digest(dest) == NEW, "Unexpected rebuilt DeskClock")
        print("Verified DeskClock", digest(dest))
        dest.rename(output)


def verify_speed(folder):
    check(folder.is_dir() and not folder.is_symlink() and
          {f.name for f in folder.iterdir()} == set(SPEED), "Incomplete DeskClock ART bundle")
    for name, expected in SPEED.items():
        path = folder / name
        check(path.is_file() and not path.is_symlink() and digest(path) == expected,
              "Unexpected DeskClock output " + name)
        print(name, path.stat().st_size, expected)


def speed(image, aosp, output):
    def prepare(original, tmp, dest):
        check(digest(original) == OLD, "Wrong original DeskClock")
        reference = original.parent / "oat/arm64/DeskClock.odex"
        check(digest(reference) == "977cf67423737c263439a13bde1b75d5a5a39753f17fb0d074d17c2994d6420a"
              and digest(reference.with_suffix(".vdex")) == SPEED["DeskClock.vdex"],
              "Unexpected DeskClock ART reference")
        build(image, aosp, dest)

    base["build_app"](image, aosp, output, "product/app/DeskClock", prepare, verify_speed)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--speed", action="store_true", help="Write the APK and ARM64 files to a new folder")
    for name in ("system", "aosp", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    (speed if args.speed else build)(args.system.absolute(), args.aosp.absolute(), args.output.absolute())
