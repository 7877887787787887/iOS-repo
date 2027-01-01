"""Build a private AOSP LatinIME boot fix with matching ARM64 precompiled code."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import struct
import zipfile
import zlib

HERE = Path(__file__).resolve().parent
apps = runpy.run_path(str(HERE / "h4-launcher-shadow.py"))
check, digest = apps["check"], apps["digest"]
REL = "product/app/LatinIME"
BASE = "6d735d0bd138973b5e75653a859ca01567f911755272949f5dbdbedd4ff6a8f4"
CERT = "28bbfe4a7b97e74681dc55c2fbb6ccb8d6c74963733f6af6ae74d8c3a6e879fd"
FILES = {
    "LatinIME.apk": "ef76fb96cf47e695dbd5c065f38de1df4b37b9aa8ccdd721ec146bdb925a8c9b",
    "LatinIME.odex": "d6dfd0e5d2ffd8e81ec335b914be8006235f8285fa2d8ee376065c8290ea0759",
    "LatinIME.vdex": "3891547d062898ad49d983ae102e6a8e56f23287bf32bd8353a6e4709ec1f2d8",
}


def boot_return(original):
    """Apply latinime-j72t-boot.patch to the pinned build without Soong intermediates."""
    check(hashlib.sha256(original).hexdigest() ==
          "96074d941cc260c7d3ee1b832ea3a893e9cc699382207c1788c349cdd3c41183", "Unknown LatinIME DEX")
    # SystemBroadcastReceiver.onReceive, BOOT_COMPLETED arm only. Keep the
    # log and toggleAppIcon call. Replace the jump to process cleanup with
    # return-void. Package replacement and locale changes keep their paths.
    call = bytes.fromhex("7110 8413 0300 2813 1a00 1b0e")
    check(original[0x6BDE0:0x6BDEC] == call and original.count(call) == 1,
          "Unexpected BOOT_COMPLETED branch")
    data = bytearray(original)
    data[0x6BDE6:0x6BDE8] = bytes.fromhex("0e00")
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    return bytes(data)


def build(system, aosp, output):
    def prepare(original, tmp, dest):
        source = aosp / "packages/inputmethods/LatinIME/java/src/com/android/inputmethod/latin"
        check(digest(source / "SystemBroadcastReceiver.java") ==
              "b52a09519a8067620a6587a25cb9266d29f6ce61d8c6deb7c9117d492a9313ef",
              "Unexpected AOSP receiver source")
        check(digest(original) == BASE, "Unknown LatinIME APK")
        with zipfile.ZipFile(original) as z:
            dex = boot_return(z.read("classes.dex"))
        apps["repack"](aosp, original, tmp, dest, {"classes.dex": dex}, "shared", CERT)

    def validate(folder):
        files = sorted(folder.iterdir())
        check([p.name for p in files] == sorted(FILES), "Incomplete keyboard bundle")
        for p in files:
            check(p.is_file() and not p.is_symlink() and digest(p) == FILES[p.name],
                  "Keyboard output differs from the tested VM build")
            print(p.name, p.stat().st_size, digest(p))

    apps["build_app"](system, aosp, output, REL, prepare, validate)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("system", "aosp", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    build(args.system.resolve(strict=True), args.aosp.resolve(strict=True), args.output.absolute())
