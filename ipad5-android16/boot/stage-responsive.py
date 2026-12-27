"""Reproduce the two reviewed files as a separate private J72t stage. No boot operations."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import struct
import subprocess
import tempfile

h = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
check, sha = h["check"], h["digest"]
IMAGES = {"system.img": (h["SYSTEM"], h["READY_SYSTEM"]),
          "vendor.img": (h["XRGB"], h["READY_VENDOR"])}
FIRMWARE = {
    "system.img": (h["READY_SYSTEM"], "205e0e30e0a8f43e5ce04c7c9191dd363ce0d734131c5ce2bcb40618500eaa98"),
    "vendor.img": (h["READY_VENDOR"], "a0e2080690a287486a0efb79f28e3ee866bbde60261c9b7f11df506b8059318a"),
}
SERVICE = {
    "system.img": (FIRMWARE["system.img"][1], "d2c6a2bc9985e4d3f4a0b2466d770f1236802e9baef790b6d30eb75ed837f9de"),
    "vendor.img": (FIRMWARE["vendor.img"][1], "c7f9a3e98417bf7db94bfbea390226de6f242ca01b8ae7a6dd730c1a9cd233cc"),
}
ADBE = {
    "system.img": (SERVICE["system.img"][1], "ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969"),
    "vendor.img": (SERVICE["vendor.img"][1], "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad"),
}
LAUNCH = {
    "system.img": (ADBE["system.img"][1], "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91"),
    "vendor.img": (ADBE["vendor.img"][1], ADBE["vendor.img"][1]),
}
BLOCK = 1 << 16
INDEX = struct.Struct("<I")


def validate(path, expected):
    check(path.is_file() and not path.is_symlink() and sha(path) == expected,
          f"Unexpected input {path.name}")


def export(original, updated, destination, images=IMAGES):
    destination.mkdir(mode=0o700)
    for name, (before, after) in images.items():
        a, b = original / name, updated / name
        validate(a, before)
        validate(b, after)
        size = a.stat().st_size
        if images is SERVICE and name == "vendor.img":
            check(size == 96 << 20, "Unexpected old vendor length")
            size = 128 << 20
        check(size == b.stat().st_size and not size % BLOCK, "Unexpected image geometry")
        with a.open("rb") as first, b.open("rb") as second, (destination / name).open("xb") as out:
            for i in range(size // BLOCK):
                old, new = first.read(BLOCK).ljust(BLOCK, b"\0"), second.read(BLOCK)
                if old != new:
                    out.write(INDEX.pack(i) + new)
            print(name, out.tell() // (BLOCK + INDEX.size), "changed blocks")


def copy_images(original, delta, dest, images=IMAGES):
    for name, (before, after) in images.items():
        src, diff, output = original / name, delta / name, dest / name
        check(src.is_file() and not src.is_symlink() and diff.is_file() and not diff.is_symlink()
              and (diff.stat().st_size == 0 if before == after else
                   0 < diff.stat().st_size <= ((48 if images is SERVICE else 12 if images is ADBE else 8) << 20)),
              "Expected empty patch only for unchanged image")
        with src.open("rb") as source, output.open("xb") as out:
            shutil.copyfileobj(source, out, 1 << 20)
        validate(output, before)
        size = output.stat().st_size
        previous = -1
        with output.open("r+b") as out, diff.open("rb") as patch:
            if images is SERVICE and name == "vendor.img":
                check(size == 96 << 20, "Unexpected source geometry")
                size = 128 << 20
                out.truncate(size)
            while header := patch.read(INDEX.size):
                index, = INDEX.unpack(header)
                data = patch.read(BLOCK)
                check(previous < index < size // BLOCK and len(data) == BLOCK, "Invalid image range")
                previous = index
                out.seek(index * BLOCK)
                out.write(data)
            out.flush()
            os.fchmod(out.fileno(), 0o400)
            os.fsync(out.fileno())
        validate(output, after)
        subprocess.run(["e2fsck", "-fn", output], check=True)
        print("PASS staged digest and ext4 check", name, flush=True)


def stage(delta, firmware=False, service=False, adbe=False, launch=False):
    def read(name):
        return Path(name).read_text().strip()

    def mount(path):
        return subprocess.check_output(["findmnt", "-nro", "SOURCE", path], text=True).strip()

    from re import fullmatch
    check(os.geteuid() == 0 and os.uname().release == "7.3.0-rc1-orchard-apple-16k"
          and Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2]
          == [b"apple,j72t", b"apple,s8003"], "Wrong running system")
    check(read("/sys/kernel/kexec/loaded") == "0", "Kernel already loaded")
    disk = fullmatch(r"/dev/(nvme0n[1-7])p3", mount("/"))
    check(disk and read(f"/sys/class/block/{disk[1]}/nsid") == "1"
          and mount("/boot") == f"/dev/{disk[1]}p2", "Unexpected Omarchy root")
    source = Path("/j72t-android-stage-5a8935f7-b08b039a")
    target = Path("/j72t-android-stage-3c384513")
    if firmware:
        source = target
        target = Path("/j72t-android-stage-205e0e30")
    if service:
        source = Path("/j72t-android-stage-205e0e30")
        target = Path("/j72t-android-stage-d2c6a2bc")
    if adbe:
        source = Path("/j72t-android-stage-d2c6a2bc")
        target = Path("/j72t-android-stage-ef78dcf8")
    if launch:
        source = Path("/j72t-android-stage-ef78dcf8")
        target = Path("/j72t-android-stage-65f9956e")
    check(source.is_dir() and source.resolve() == source and source.stat().st_uid == 0
          and source.stat().st_mode & 0o777 == 0o700 and source.stat().st_dev == Path("/").stat().st_dev,
          "Expected private original stage")
    check(not target.exists() and not target.is_symlink() and shutil.disk_usage("/").free > 3 << 30,
          "Destination must be new with at least 3 GiB free")
    with tempfile.TemporaryDirectory(dir="/", prefix=".j72t-responsive-") as tmp:
        dest = Path(tmp) / "pair"
        dest.mkdir(mode=0o700)
        copy_images(source, delta, dest, LAUNCH if launch else ADBE if adbe else SERVICE if service else FIRMWARE if firmware else IMAGES)
        # Use no-clobber publication. An interrupted copy cannot become the selected pair.
        subprocess.run(["mv", "-Tn", dest, target], check=True)
        check(not dest.exists(), "Concurrent stage collision")
        subprocess.run(["sync", "-f", target], check=True)
    print("Independent files staged. Boot volume untouched.")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    version = parser.add_mutually_exclusive_group()
    version.add_argument("--firmware", action="store_true")
    version.add_argument("--service", action="store_true")
    version.add_argument("--adbe", action="store_true")
    version.add_argument("--launch", action="store_true")
    sub = parser.add_subparsers(dest="action", required=True)
    create = sub.add_parser("export")
    for key in ("original", "updated", "destination"):
        create.add_argument(key, type=Path)
    sub.add_parser("stage").add_argument("delta", type=Path)
    args = parser.parse_args()
    if args.action == "export":
        export(args.original, args.updated, args.destination, LAUNCH if args.launch else ADBE if args.adbe else SERVICE if args.service else FIRMWARE if args.firmware else IMAGES)
    else:
        stage(args.delta, args.firmware, args.service, args.adbe, args.launch)
