"""Build a disposable motion or log-retention overlay for the pinned KVM disk."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
from typing import NamedTuple

policy = runpy.run_path(str(Path(__file__).with_name("h4-vm-policy-guest.py")))
DISK = "1e986b5497c1eca8e2879206a2afa1c3caf95920ed187ace5f9135fe0df9525a"
GUEST = "cd34a6844f25a4c43853aa072366c6358f06b139a26fe5ec078960684b042c12"
SYSTEM = "38fa239fbd5fa8cb57b881029152d312aa35ebb7889423294c76ba89ef89614a"
BEFORE = "d7d10e166d3f89ad4b18057dc7aa43390100339f6ee80da5fd89dfc7e66f3f77"
AFTER = "6b3eaccfc4e1213b2cacdc17e834ca4fea6268a25ed20e07e1e5e07d3ddf73a4"
DELTA = "24999a4e8ed898c9c4e1b0c9257921940beac375cbaf38fc0e2462168cbd9427"
RAMDISK = "19f17ac84ba0257abd387f7f4875f9829775647b2d58569aa6c579625c2273a9"
OFFSET = 94799872 * 512
B = 4096
CLUSTER = 65536
# Inode 14 in this fixture starts with a contiguous 28,891-block extent.
VENDOR_BLOCK = 358035
CHANGES = (0, 1, 2, 3, 37, 28877, 28884, 28885, 28886)


class Profile(NamedTuple):
    vendor: str
    delta: str
    ramdisk: str
    changes: tuple[int, ...]


MOTION = Profile(AFTER, DELTA, RAMDISK, CHANGES)
HISTORY = Profile(
    "7363002055f17719f7910730f9f2fa7e9aa66516dc7f9c82384eff8db28853d0",
    "103b21ac86dbeb6eb1ee0c0abc7a07e99b7356a748dbae4a1561787744a34fc2",
    "8f00a0d6f881e8354b76caf8f0f344afdcbbcdb3715367cfde3c1a30187ce0f2",
    (21, 10750))


def check(data, digest):
    if policy["digest"](data) != digest:
        raise ValueError("Unexpected VM input or output " + digest)


def pack(old, new, profile=MOTION):
    check(old, BEFORE)
    check(new, profile.vendor)
    if tuple(i for i in range(len(old) // B)
             if old[i*B:i*B+B] != new[i*B:i*B+B]) != profile.changes:
        raise ValueError("Unexpected changed vendor blocks")
    result = b"".join(new[i*B:i*B+B] for i in profile.changes)
    check(result, profile.delta)
    return result


def history_blocks(before):
    """Extend one existing init file in an isolated copy of the pinned vendor image."""
    src = before.read_bytes()
    check(src, BEFORE)
    path = "/etc/init/init.j72s.memory.rc"
    extra = Path(__file__).with_name("h4-history.rc").read_bytes().replace(b"\r\n", b"\n")
    with tempfile.TemporaryDirectory() as scratch:
        image = Path(scratch) / "vendor.img"
        image.write_bytes(src)

        def read_rc():
            return subprocess.check_output(["debugfs", "-R", "cat " + path, image])

        old = read_rc()
        check(old, "6e75922e5fc6540b70c2be9b99e627dcc44f858049ec02a6b62e60b6fbd2ef27")
        new = old + b"\n" + extra
        offset = HISTORY.changes[1] * B
        if len(new) > B or src[offset:offset+B] != old.ljust(B, b"\0"):
            raise ValueError("Unexpected vendor init file extent")
        with image.open("r+b") as f:
            f.seek(offset)
            f.write(new)
        subprocess.run(["debugfs", "-w", "-R", f"sif {path} size {len(new)}", image], check=True)
        if read_rc() != new:
            raise ValueError("Vendor init file did not round-trip")
        subprocess.run(["e2fsck", "-fn", image], check=True)
        return pack(src, image.read_bytes(), HISTORY)


def manifest(vendor):
    return f"{SYSTEM}  system.img\n{vendor}  vendor.img\n".encode()


def ramdisk(guest, profile=MOTION):
    check(guest, GUEST)
    raw = gzip.decompress(guest)
    if raw.count(manifest(BEFORE)) != 1:
        raise ValueError("Unexpected original image manifest")
    entry = policy["entry"]
    extra = (entry(1, "images.sha256", 0o100600, manifest(profile.vendor))
             + entry(0, "TRAILER!!!", 0, b""))
    extra += bytes(-len(extra) % 512)
    # Pin the gzip OS byte for a reproducible stream across Python versions.
    trailer = bytearray(gzip.compress(extra, 6, mtime=0))
    trailer[9] = 3
    result = guest + trailer
    if gzip.decompress(result) != raw + extra:
        raise ValueError("Unexpected initramfs changes")
    check(result, profile.ramdisk)
    return result


def read_image(disk, offset, size, dest, *, pass_fds=()):
    spec = (f"driver=raw,offset={offset},size={size},file.driver=qcow2,"
            "file.file.driver=file,file.file.filename=" + str(disk).replace(",", ",,"))
    subprocess.run(["qemu-img", "convert", "--image-opts", spec, "-O", "raw", dest],
                   pass_fds=pass_fds, check=True)
    if dest.stat().st_size != size:
        raise ValueError("Short read from VM disk")


def verify(disk, profile=MOTION):
    # The Pi stores the overlays on SD. Keep the multi-GiB verification
    # scratch images in anonymous memory and close them before VM launch.
    with os.fdopen(os.memfd_create("stage"), "w+b") as outer:
        fds = (outer.fileno(),)
        stage = Path(f"/proc/self/fd/{outer.fileno()}")
        read_image(disk, OFFSET, 2 << 30, stage, pass_fds=fds)
        subprocess.run(["e2fsck", "-fn", stage], pass_fds=fds, check=True)
        for inode, expected in ((13, SYSTEM), (14, profile.vendor)):
            with os.fdopen(os.memfd_create("inner"), "w+b") as image:
                subprocess.run(["debugfs", "-R", f"cat <{inode}>", stage],
                               pass_fds=fds, stdout=image, check=True)
                image.seek(0)
                if hashlib.file_digest(image, "sha256").hexdigest() != expected:
                    raise ValueError(f"Readback mismatch on inode {inode}")
                if inode == 14:
                    fd = image.fileno()
                    subprocess.run(["e2fsck", "-fn", f"/proc/self/fd/{fd}"], pass_fds=[fd], check=True)


def derive(disk, guest, blocks, out, profile=MOTION):
    disk = disk.resolve(strict=True)
    if not disk.is_file() or disk.stat().st_size != 524288:
        raise ValueError("Expected a small 639 QCOW2 overlay")
    check(disk.read_bytes(), DISK)
    check(blocks, profile.delta)
    initrd = ramdisk(guest, profile)
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory(dir=out) as scratch:
        tmp = Path(scratch).absolute()
        changes = {}
        for j, n in enumerate(profile.changes):
            pos = OFFSET + (VENDOR_BLOCK + n) * B
            base = pos // CLUSTER * CLUSTER
            if base not in changes:
                path = tmp / str(base)
                read_image(disk, base, CLUSTER, path)
                changes[base] = bytearray(path.read_bytes())
            changes[base][pos-base:pos-base+B] = blocks[j*B:j*B+B]
        # A sparse logical disk, never a physical block device.
        delta = tmp / "delta"
        with delta.open("xb") as f:
            f.truncate(120 << 30)
            for base, data in changes.items():
                if not any(data):
                    raise ValueError("An empty cluster would expose the backing image")
                f.seek(base)
                f.write(data)
        target = tmp / "disk1.qcow2"
        subprocess.run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", delta, target], check=True)
        subprocess.run(["qemu-img", "rebase", "-u", "-f", "qcow2", "-F", "qcow2",
                        "-b", disk, target], check=True)
        subprocess.run(["qemu-img", "check", target], check=True)
        verify(target, profile)
        target.rename(out / target.name)
    (out / "images.sha256").write_bytes(manifest(profile.vendor))
    (out / "guest.gz").write_bytes(initrd)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode, args in (("pack", ("before", "after", "output")),
                       ("history", ("before", "output")),
                       ("derive", ("disk", "guest", "blocks", "output"))):
        command = commands.add_parser(mode)
        if mode != "history":
            command.add_argument("--history", action="store_true", help="Select trial 642")
        for arg in args:
            command.add_argument(arg, type=Path)
    ns = parser.parse_args()
    selected = HISTORY if ns.mode == "history" or ns.history else MOTION
    if ns.mode in ("pack", "history"):
        packed = (history_blocks(ns.before) if ns.mode == "history" else
                  pack(ns.before.read_bytes(), ns.after.read_bytes(), selected))
        with ns.output.open("xb") as stream:
            stream.write(packed)
    else:
        derive(ns.disk, ns.guest.read_bytes(), ns.blocks.read_bytes(), ns.output, selected)
