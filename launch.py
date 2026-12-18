#!/usr/bin/env python3
"""Verify a release, export an N94 FIT, or run the Alpine image in QEMU."""

import argparse
import hashlib
import io
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
from zipfile import BadZipFile, ZipFile

from fit import make_fit


KERNEL = "zImage-n94"
DTB = "s5l8940x-n94-ram.dtb"
INITRAMFS = "initramfs-n94.cpio.gz"
FILES = (KERNEL, DTB, INITRAMFS)
FLASH_NODE = "/soc@30000000/flash-controller@1200000"
N94_KERNEL_LOAD = 0x82000000


def verify_bundle(bundle):
    def verified(reader):
        checksums = {}
        for line in reader("SHA256SUMS").decode("ascii").splitlines():
            match = re.fullmatch(r"([a-fA-F0-9]{64})  ([^/\\]+)", line)
            if not match or match[2] in checksums:
                raise ValueError("Invalid or duplicate entry in SHA256SUMS")
            checksums[match[2]] = match[1].lower()
        contents = {}
        for name in FILES:
            if name not in checksums:
                raise ValueError(f"SHA256SUMS is missing {name}")
            data = reader(name)
            digest = hashlib.sha256(data).hexdigest()
            if digest != checksums[name]:
                raise ValueError(f"SHA-256 mismatch for {name}")
            contents[name] = data
        if contents[KERNEL][36:40] != b"\x18\x28\x6f\x01":
            raise ValueError("Expected an ARM zImage kernel")
        if contents[DTB][:4] != b"\xd0\x0d\xfe\xed":
            raise ValueError("Expected a flattened device tree")
        if contents[INITRAMFS][:3] != b"\x1f\x8b\x08":
            raise ValueError("Expected a gzip-compressed initramfs")
        return contents

    if bundle.is_dir():
        return verified(lambda name: (bundle / name).read_bytes())
    with ZipFile(bundle) as archive:
        manifests = [entry for entry in archive.namelist() if PurePosixPath(entry).name == "SHA256SUMS"]
        if len(manifests) != 1:
            raise ValueError("Expected one SHA256SUMS manifest in the bundle")
        directory = PurePosixPath(manifests[0]).parent

        def read_member(name):
            entry = (directory / name).as_posix()
            if archive.namelist().count(entry) != 1:
                raise ValueError(f"Missing or duplicate bundle entry for {name}")
            return archive.read(entry)

        return verified(read_member)


def export_n94_fit(contents, output):
    from pyfdt.pyfdt import FdtBlobParse

    tree = FdtBlobParse(io.BytesIO(contents[DTB])).to_fdt()
    compatible = tree.resolve_path("/compatible")
    flash_status = tree.resolve_path(f"{FLASH_NODE}/status")
    if "apple,n94ap" not in getattr(compatible, "strings", []):
        raise ValueError("The device tree targets a board other than iPhone 4S N94")
    if getattr(flash_status, "strings", []) != ["disabled"]:
        raise ValueError("The N94 device tree must disable internal flash")
    image = make_fit(contents[KERNEL], contents[DTB], contents[INITRAMFS],
                     name="iPhone 4S N94 Alpine RAM boot", load_address=N94_KERNEL_LOAD)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        staged = Path(work) / output.name
        staged.write_bytes(image)
        staged.replace(output)


def find_qemu(explicit_path):
    if explicit_path:
        return explicit_path
    found = shutil.which("qemu-system-arm")
    if found:
        return found
    for path in (
        Path("C:/Program Files/qemu/qemu-system-arm.exe"),
        Path.home() / ".cache/n94-alpine-build/qemu/qemu-system-arm.exe",
    ):
        if path.is_file():
            return str(path)
    raise ValueError("Install QEMU for ARM or supply --qemu with the executable path")


def run_qemu(contents, kernel, qemu):
    if not kernel.is_file():
        raise ValueError("Supply Alpine ARMv7 vmlinuz-virt with --kernel")
    executable = find_qemu(qemu)
    with tempfile.TemporaryDirectory() as work:
        initramfs = Path(work) / INITRAMFS
        initramfs.write_bytes(contents[INITRAMFS])
        print("Starting the Alpine ARMv7 virtual console. Press Enter when prompted.", flush=True)
        return subprocess.run([
            executable, "-machine", "virt", "-cpu", "cortex-a15", "-m", "512",
            "-display", "none", "-monitor", "none", "-serial", "stdio", "-nic", "none",
            "-kernel", str(kernel), "-initrd", str(initramfs),
            "-append", "console=ttyAMA0 rdinit=/init quiet",
        ]).returncode


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", required=True, type=Path, help="release ZIP or extracted bundle directory")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("verify", help="validate the three boot files")
    fit = commands.add_parser("fit", help="export an N94 U-Boot FIT file")
    fit.add_argument("--output", required=True, type=Path)
    qemu = commands.add_parser("qemu", help="boot Alpine userspace in an ARM virtual machine")
    qemu.add_argument("--kernel", type=Path, default=Path(__file__).with_name("vmlinuz-virt"))
    qemu.add_argument("--qemu", help="path to qemu-system-arm")
    args = parser.parse_args()
    try:
        contents = verify_bundle(args.bundle)
        print("Verified SHA-256 for the N94 kernel, DTB, and initramfs.", flush=True)
        if args.command == "fit":
            export_n94_fit(contents, args.output)
            print(f"Wrote {args.output.resolve()}")
        elif args.command == "qemu":
            return run_qemu(contents, args.kernel, args.qemu)
    except ModuleNotFoundError as error:
        if error.name != "pyfdt":
            raise
        parser.error("FIT export requires pyfdt. Install it with python -m pip install -r requirements.txt")
    except (OSError, BadZipFile, ValueError) as error:
        parser.error(str(error))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
