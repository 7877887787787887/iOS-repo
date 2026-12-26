#!/usr/bin/env python3
"""Bind the unpaired J72t tablet profile to the tested startup files, offline."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

project = Path(__file__).resolve().parents[1]
startup = runpy.run_path(str(project / "build-j72t-startup.py"))
digest = startup["digest"]
read = startup["read"]
SYSTEM = "05e027f497de46c5026981fc812a34e1b9450ed864da3a067bdccfdccf30cbf2"
VENDOR = "0768fd8af3745f3cc61ccafb6ee3db2aa2f4d38028a5164d03aa22f202b78638"
INIT = "237cae5c35278a282cda8732b4693d55c4627d09c95578674c9d8f52fc67c896"
KERNEL_LIST = "82443ab32e6efdc133b3ebdafbc26e6effd1d95067c5572469ca96ffa866d728"
FSTAB = "20116650065ef1d4373775d195ffe6e842cd20643479d0c6153a394d85cc6276"


def check(path, expected):
    if path.is_symlink() or not path.is_file() or digest(path) != expected:
        raise ValueError(f"Unexpected input or digest for {path}")


def manifest(folder, names):
    with (folder / "SHA256SUMS").open("w", encoding="ascii") as output:
        for name in names:
            print(digest(folder / name), name, sep="  ", file=output)


def tablet_packager(validation, work, vendor):
    # Only the tablet vendor duplicates the ramdisk table for second-stage fs_mgr.
    table = project / "j72t-ui-product/fstab.j72t"
    check(table, FSTAB)
    if read(vendor, "cat /etc/fstab.j72t") != table.read_bytes():
        raise ValueError("Vendor and ramdisk mount tables differ")
    # The board packager resolves its storage helper relative to __file__.
    (work / "scripts").symlink_to(validation.resolve().parent / "scripts", target_is_directory=True)
    (work / "validation").mkdir()
    script = work / "validation/package_j72s_first_stage.py"
    script.write_text((validation / script.name).read_text())
    patch = Path(__file__).with_name("tablet-first-stage.patch")
    subprocess.run(["patch", "--batch", "--forward", "-F0", script], check=True,
                   input=patch.read_text(), text=True)
    return script


def build(args, work):
    if not (args.tablet / "HOST-ONLY.txt").is_file() or (args.tablet / "VM-ONLY.txt").exists():
        raise ValueError("Expected the host-only tablet profile")
    check(args.second_stage, startup["SECOND_STAGE"])
    check(args.init, INIT)
    check(args.kernel / "SHA256SUMS", KERNEL_LIST)
    result = work / "export"
    result.mkdir()
    warning = "Host tests only. Software credentials. No hardware isolation or verified recovery.\n"
    for name in ("HOST-ONLY.txt", "INCOMPLETE"):
        (result / name).write_text(warning)
    for name, expected in (("system.img", SYSTEM), ("vendor.img", VENDOR)):
        source = args.tablet / name
        if not source.is_file() or source.is_symlink():
            raise ValueError(f"Expected regular file {source}")
        shutil.copyfile(source, result / name)
        check(result / name, expected)
    system = result / "system.img"
    startup["install_startup"](system, args.second_stage, work)
    if read(system, "stat /system/product/etc/security/adb_keys"):
        raise ValueError("Unexpected pairing key in tablet system")
    for image in (system, result / "vendor.img"):
        subprocess.run(["e2fsck", "-fn", image], check=True)
    shutil.copyfile(args.init, result / "init")
    (result / "init").chmod(0o700)
    check(result / "init", INIT)
    kernel = result / "kernel"
    kernel.mkdir()
    shutil.copyfile(args.kernel / "SHA256SUMS", kernel / "SHA256SUMS")
    check(kernel / "SHA256SUMS", KERNEL_LIST)
    names = ["init", "system.img", "vendor.img", "kernel/SHA256SUMS"]
    for line in (kernel / "SHA256SUMS").read_text().splitlines():
        expected, name = line.split()
        shutil.copyfile(args.kernel / name, kernel / name)
        check(kernel / name, expected)
        names.append("kernel/" + name)
    manifest(result, names)
    stage = result / "first-stage-inputs"
    script = tablet_packager(args.validation, work, result / "vendor.img")
    env = dict(os.environ, PYTHONPATH=os.pathsep.join(
        (str(args.validation.resolve()), os.environ.get("PYTHONPATH", ""))))
    subprocess.run([sys.executable, "-B", script,
                    "--prepare-internal", "--kernel", kernel, "--init", result / "init",
                    "--early-storage", kernel / "j72t-internal-nvme-overlay.tar.gz",
                    "--system", system, "--vendor", result / "vendor.img", "--output", stage],
                   check=True, env=env)
    manifest(result, names + ["first-stage-inputs/SHA256SUMS"])
    for folder in (result, kernel, stage):
        subprocess.run(["sha256sum", "--strict", "-c", "SHA256SUMS"], cwd=folder, check=True)
    result.rename(args.output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for field in ("tablet", "second_stage", "init", "kernel", "validation", "output"):
        parser.add_argument(field, type=Path)
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("Use a new output directory")
    os.umask(0o077)
    os.environ["E2FSPROGS_FAKE_TIME"] = "1798153200"
    with tempfile.TemporaryDirectory(dir=args.output.absolute().parent) as tmp:
        build(args, Path(tmp))


if __name__ == "__main__":
    main()
