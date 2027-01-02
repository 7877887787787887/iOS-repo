"""Keep the system keyboard setup icon from moving the drawer during a press."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
ime = runpy.run_path(str(HERE / "h4-latinime.py"))
feedback = runpy.run_path(str(HERE / "h4-feedback.py"))
check, digest = ime["check"], ime["digest"]
APK = "/system/product/app/LatinIME/LatinIME.apk"
XML = "AndroidManifest.xml"
OLD = ime["FILES"]["LatinIME.apk"]


def manifest(data):
    check(hashlib.sha256(data).hexdigest() == "d782f62774bbbf1df4a61be6f0d08ad548e517428e39875c4b8b2134a7573f33",
          "Unexpected LatinIME manifest")
    # Use the existing enabled resource after android:name in SetupActivity.
    # SystemBroadcastReceiver can still enable the activity on user request.
    flag = struct.pack("<IIIHBBI", 97, 6, 0xffffffff, 8, 0, 18, 0)
    result = bytearray(data[:10660] + flag + data[10660:])
    struct.pack_into("<I", result, 4, len(result))
    struct.pack_into("<I", result, 10544+4, 176+len(flag))
    struct.pack_into("<H", result, 10544+28, 8)
    return bytes(result)


def build(system, aosp, apk, target):
    check(system.is_file() and not system.is_symlink() and digest(system) == feedback["SYSTEM"],
          "Expected the 646 VM system")
    aapt = aosp / "prebuilts/sdk/tools/linux/bin/aapt"

    def xml(path):
        return subprocess.check_output([aapt, "dump", "xmltree", path, XML])

    with tempfile.TemporaryDirectory(dir=apk.parent) as temp:
        work = Path(temp)
        src, dest = work / "original.apk", work / "LatinIME.apk"
        with src.open("xb") as f:
            subprocess.run(["debugfs", "-R", "cat "+APK, system], stdout=f, check=True)
        check(digest(src) == OLD, "Wrong LatinIME")
        with zipfile.ZipFile(src) as z:
            edits = {XML: manifest(z.read(XML))}
        ime["apps"]["repack"](aosp, src, work, dest, edits, "shared", ime["CERT"])
        before = xml(src)
        name = b'        A: android:name(0x01010003)="com.android.inputmethod.latin.setup.SetupActivity"'
        name += b' (Raw: "com.android.inputmethod.latin.setup.SetupActivity")\n'
        disabled = b"        A: android:enabled(0x0101000e)=(type 0x12)0x0\n"
        check(before.count(name) == 1 and before.replace(name, name+disabled) == xml(dest),
              "Unexpected decoded manifest change")
        check(digest(dest) == "8d1dbd344a6cc348e47804b31dc5a20a1bec65c2782eb68343a1e12030ad21b1",
              "Unexpected keyboard APK")
        with tempfile.TemporaryDirectory(dir=target.parent) as scratch:
            image = Path(scratch) / "system.img"
            shutil.copyfile(system, image)
            check(digest(image) == feedback["SYSTEM"], "Unexpected system copy")
            tools = feedback["motion"]["image_tools"]
            tools["replace"](image, APK, OLD, dest.read_bytes(), b"object_r:system_file:s0", same_blocks=True)
            subprocess.run(["e2fsck", "-fn", image], check=True)
            check(digest(image) == feedback["original"]["GRID"].system, "Unexpected system image")
            os.link(image, target)
        os.link(dest, apk)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("system", "aosp", "apk", "target"):
        parser.add_argument(arg, type=Path)
    args = parser.parse_args()
    build(args.system, args.aosp, args.apk, args.target)
