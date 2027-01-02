"""Precompile Files against the exact J72t 671 system without changing app contents."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
api = runpy.run_path(str(HERE / "build-vm-settings-art.py"))
im = api["helpers"]
check, digest = im["check"], im["digest"]
vm = runpy.run_path(str(HERE / "derive-h4-motion-vm.py"))
profile = vm["FILES"]
REL = "priv-app/DocumentsUI"
OAT = "/system/" + REL + "/oat/arm64/DocumentsUI."
APK = "6f5f81b96857bda88ce32b8a927e9be5fdfaf0d104d71fd3c1c5f3b1fedfecff"
ORIG = "9b15c63ef59714a6ebf04377e6ac158ed5b24e349b9d6a092dd0708f734e79cd"
VDEX = "0c40c81949f4a39248504bf380e7895d074b776532875dba0be0919eac123fc4"
SPEED = "0f3d47fc1dbd983d4c614c2e8f97f6d61e0583dfcd38d7a6e03be8381e707c1e"


def checked(path, pin):
    check(path.is_file() and not path.is_symlink() and digest(path) == pin,
          "Expected matching regular file " + path.name)


def inventory(folder):
    check(folder.is_dir() and not folder.is_symlink()
          and {x.name for x in folder.iterdir()} == {"DocumentsUI.odex", "DocumentsUI.vdex"},
          "Wrong Files bundle contents")
    compiled = folder / "DocumentsUI.odex"
    checked(compiled, SPEED)
    checked(compiled.with_suffix(".vdex"), VDEX)
    return compiled.read_bytes()


def compile_files(system, aosp, output):
    checked(system, profile.parent.system)
    check(not output.exists() and not output.is_symlink(), "Use a new bundle directory")
    check(shutil.disk_usage("/dev/shm").free > 2 << 30, "Insufficient RAM workspace")
    audit = runpy.run_path(str(HERE / "audit-h4-package.py"))
    avb = runpy.run_path(str(aosp / "external/avb/avbtool.py"))
    compiler = aosp / "prebuilts/module_sdk/art/current/host-exports/x86_64/bin/dex2oat64"
    with tempfile.TemporaryDirectory(dir="/dev/shm") as td, tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(td)
        audit["extract"](system, root / "src")
        tree = root / "src/system"
        for name in ("apex", "originals"):
            (root / name).mkdir()
        for path in sorted((tree / "apex").iterdir()):
            if path.suffix in (".apex", ".capex"):
                audit["unpack_apex"](path, root / "apex", avb, root / "originals")
        app = tree / REL
        apk = app / "DocumentsUI.apk"
        orig = app / "oat/arm64/DocumentsUI.odex"
        checked(apk, APK)
        checked(orig, ORIG)
        checked(orig.with_suffix(".vdex"), VDEX)
        dest = Path(tmp) / "bundle"
        api["compile_app"](compiler, tree, root / "apex", orig, apk, dest, REL)
        inventory(dest)
        dest.rename(output)
    print("PASS Files ARM64 speed, matching classpath and unchanged VDEX")


def update(image, folder):
    checked(image, profile.parent.system)
    check(image.stat().st_nlink == 1, "Expected private copy")
    code = inventory(folder)
    im["update"](image, OAT + "odex", "system_file", ORIG, lambda _: code)
    checked(image, profile.system)
    old = subprocess.check_output(["debugfs", "-R", "cat " + OAT + "vdex", image])
    check(hashlib.sha256(old).hexdigest() == VDEX, "Files verification data changed")


def stage(system, folder, output):
    checked(system, profile.parent.system)
    check(not output.exists() and not output.is_symlink(), "Use a new system output")
    with tempfile.TemporaryDirectory(dir=output.parent) as td:
        copy = Path(td) / "system.img"
        shutil.copyfile(system, copy)
        update(copy, folder)
        copy.rename(output)
    print("PASS Files system", profile.system)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="mode", required=True)
    for mode, arg in (("build", "aosp"), ("stage", "bundle")):
        op = cmd.add_parser(mode)
        for key in ("system", arg, "output"):
            op.add_argument(key, type=Path)
    ns = parser.parse_args()
    if ns.mode == "build":
        compile_files(ns.system, ns.aosp.resolve(strict=True), ns.output)
    else:
        stage(ns.system, ns.bundle, ns.output)
