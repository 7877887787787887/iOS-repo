#!/usr/bin/env python3
"""Build the N94 kernel, device tree and Alpine RAM filesystem bundle."""

import argparse
import gzip
import hashlib
import io
from pathlib import Path, PurePosixPath
import shutil
import stat
import struct
import tarfile
import tempfile
from urllib.request import urlopen

from pyfdt.pyfdt import FdtBlobParse, FdtPropertyStrings

import peripherals


PROJECT = Path(__file__).resolve().parent
ALPINE_URL = "https://dl-cdn.alpinelinux.org/alpine/v3.25/releases/armv7/"
ORCHARD_URL = "https://github.com/OrchardLinux/orchard/releases/download/v0.4.5/"
ALPINE = "alpine-minirootfs-3.25.1-armv7.tar.gz"
PLATFORM = "platform-apple-armv7.tar.gz"
CONFIG = "config-apple-armv7"
PLATFORM_FILES = "usr/lib/modules/6.12.0-orchard-apple-armv7/"
FLASH_NODE = "/soc@30000000/flash-controller@1200000"
BOOTARGS = "earlycon=s3c6400,0x32500000 lpj=5000000 console=tty0 console=ttySAC0,115200 rdinit=/init"


def sha256(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def verified_download(cache, name, base_url, checksum):
    path = cache / name
    if path.exists() and sha256(path) == checksum:
        return path

    print(f"Downloading {name}", flush=True)
    with tempfile.TemporaryDirectory(dir=cache) as temp:
        downloaded = Path(temp) / name
        with urlopen(base_url + name, timeout=60) as source, downloaded.open("wb") as target:
            shutil.copyfileobj(source, target)
        if sha256(downloaded) != checksum:
            raise ValueError(f"SHA-256 mismatch for {name}")
        downloaded.replace(path)
    return path


def prepare_device_tree(blob):
    tree = FdtBlobParse(io.BytesIO(blob)).to_fdt()
    if "apple,n94ap" not in tree.resolve_path("/compatible").strings:
        raise ValueError("Expected the iPhone 4S N94 device tree")
    if tree.resolve_path(f"{FLASH_NODE}/compatible").strings != ["apple,s5l8940x-fmi"]:
        raise ValueError("Unexpected N94 internal flash controller")

    flash = tree.resolve_path(FLASH_NODE)
    flash[flash.index("status")] = FdtPropertyStrings("status", ["disabled"])
    chosen = tree.resolve_path("/chosen")
    chosen[chosen.index("bootargs")] = FdtPropertyStrings("bootargs", [BOOTARGS])
    # The loader supplies the actual addresses after placing the initramfs in memory.
    chosen.remove("linux,initrd-start")
    chosen.remove("linux,initrd-end")
    return tree.to_dtb()


def write_cpio_entry(output, inode, name, mode, data=b"", uid=0, gid=0, device=(0, 0)):
    name_bytes = name.encode("utf-8") + b"\x00"
    fields = (inode, mode, uid, gid, 1, 0, len(data), 0, 0, *device, len(name_bytes), 0)
    header = b"070701" + "".join(f"{value:08x}" for value in fields).encode("ascii")
    output.write(header)
    output.write(name_bytes)
    output.write(bytes(-(len(header) + len(name_bytes)) % 4))
    output.write(data)
    output.write(bytes(-len(data) % 4))


def build_initramfs(archive, destination, peripheral_files=()):
    with tarfile.open(archive, "r:gz") as alpine, destination.open("wb") as raw:
        with gzip.GzipFile(filename="", fileobj=raw, mode="wb", mtime=0) as output:
            members = sorted(alpine.getmembers(), key=lambda member: len(PurePosixPath(member.name).parts))
            paths = {}
            for inode, member in enumerate(members, 1):
                path = PurePosixPath(member.name)
                if path.is_absolute() or ".." in path.parts:
                    raise ValueError(f"Unexpected tar path {member.name}")
                if path in paths:
                    raise ValueError(f"Duplicate tar entry {member.name}")
                if member.isdir():
                    mode, data = stat.S_IFDIR, b""
                elif member.issym():
                    mode, data = stat.S_IFLNK, member.linkname.encode("utf-8")
                elif member.isreg() or member.islnk():
                    mode, data = stat.S_IFREG, alpine.extractfile(member).read()
                else:
                    raise ValueError(f"Unexpected tar entry {member.name}")
                paths[path] = mode
                write_cpio_entry(output, inode, str(path), mode | member.mode, data, member.uid, member.gid)

            # The kernel needs a console before PID 1 can mount devtmpfs.
            inode = len(members) + 1
            write_cpio_entry(output, inode, "dev/console", stat.S_IFCHR | 0o600, device=(5, 1))
            for offset, (source, target) in enumerate((("init", "init"), ("n94-info", "usr/bin/n94-info")), 1):
                data = (PROJECT / "rootfs" / source).read_text(encoding="utf-8").encode("utf-8")
                write_cpio_entry(output, inode + offset, target, stat.S_IFREG | 0o755, data)
            inode += 3
            for name, mode, data in peripheral_files:
                path = PurePosixPath(name)
                for directory in reversed(path.parents):
                    if directory not in paths:
                        write_cpio_entry(output, inode, str(directory), stat.S_IFDIR | 0o755)
                        paths[directory] = stat.S_IFDIR
                        inode += 1
                    elif paths[directory] != stat.S_IFDIR:
                        raise ValueError(f"Peripheral directory conflicts with {directory}")
                if path in paths:
                    raise ValueError(f"Peripheral file conflicts with {name}")
                write_cpio_entry(output, inode, name, mode, data)
                paths[path] = stat.S_IFMT(mode)
                inode += 1
            write_cpio_entry(output, 0, "TRAILER!!!", 0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=PROJECT / ".cache")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--peripherals", type=Path, metavar="ALPINE_USERSPACE_TAR_GZ",
                        help="use the Alpine hardware userspace archive with the N94 module set")
    parser.add_argument("--firmware-dir", type=Path, help="add board-matched firmware to a private peripheral build")
    args = parser.parse_args()
    if args.firmware_dir and not args.peripherals:
        parser.error("--firmware-dir requires --peripherals")
    if args.output is None:
        name = "n94-alpine-peripherals" if args.peripherals else "n94-alpine-ram"
        args.output = PROJECT / "outputs" / name
    args.cache.mkdir(parents=True, exist_ok=True)
    args.output.mkdir(parents=True, exist_ok=True)

    alpine = verified_download(args.cache, ALPINE, ALPINE_URL,
                               "8613f913a130001b88e2477f6c032da5c170eb7854aff9a5f3e25c6225235469")
    platform = verified_download(args.cache, PLATFORM, ORCHARD_URL,
                                 "ef9471992cdfd1d45410fb34103c9a572da2d32d577c5dc9e2aaa92248c09b1d")
    config = verified_download(args.cache, CONFIG, ORCHARD_URL,
                               "f7b1e803e4862bd08c4920728978fc05786ab6204c42631639f40ec98a164780")

    extra_files = []
    with tarfile.open(platform, "r:gz") as files:
        kernel = files.extractfile(PLATFORM_FILES + "vmlinuz").read()
        stock_dtb = files.extractfile(PLATFORM_FILES + "dtb/s5l8940x-n94.dtb").read()
        if args.peripherals:
            extra_files.extend(peripherals.platform_entries(files, PLATFORM_FILES))
    if struct.unpack_from("<I", kernel, 0x24)[0] != 0x016F2818:
        raise ValueError("Orchard kernel is missing the ARM zImage magic")

    if args.peripherals:
        for name in ("n94-hw", "n94-gpu"):
            script = (PROJECT / "rootfs" / name).read_text(encoding="utf-8").encode()
            extra_files.append((f"usr/bin/{name}", stat.S_IFREG | 0o755, script))
        extra_files.append(("usr/share/n94/color-bars.xrgb", stat.S_IFREG | 0o644, peripherals.color_bars()))
    if args.firmware_dir:
        extra_files.extend(peripherals.firmware_entries(args.firmware_dir))

    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        stage = Path(temp)
        (stage / "zImage-n94").write_bytes(kernel)
        (stage / "s5l8940x-n94-ram.dtb").write_bytes(prepare_device_tree(stock_dtb))
        build_initramfs(args.peripherals or alpine, stage / "initramfs-n94.cpio.gz", extra_files)
        shutil.copyfile(config, stage / "kernel.config")
        shutil.copyfile(PROJECT / "README.md", stage / "README.md")
        if args.peripherals:
            for name in ("PERIPHERALS.md", "TESTING.md"):
                shutil.copyfile(PROJECT / name, stage / name)
        sums = "".join(f"{sha256(path)}  {path.name}\n" for path in sorted(stage.iterdir()))
        (stage / "SHA256SUMS").write_text(sums, encoding="ascii", newline="\n")
        for path in stage.iterdir():
            path.replace(args.output / path.name)

    print(f"Built and checksummed {args.output.resolve()}")


if __name__ == "__main__":
    main()
