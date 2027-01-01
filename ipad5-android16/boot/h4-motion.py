"""Build a reduced-motion Quickstep for the private J72t Canvas VM."""
import argparse
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import zipfile

here = Path(__file__).resolve().parent
press = runpy.run_path(str(here / "h4-press.py"))
base, check = press["base"], press["check"]
image_tools = runpy.run_path(str(here / "prepare-h4-mapper-vm.py"))
SOURCE_SYSTEM = "7e43f644ad3ab362b8fb21ddcd0b60152c0c70e0c8436cac3cdf80e655c8c5fa"
OUTPUT_SYSTEM = "6432d7bb62bdaa78a1957f66f82d1f8eb705e22af05c95729455163849498083"
INPUT = "887e3b6b5b8e8aeb125cda33a53e79a8f59d961192716506ec5aba7ff0b6aebe"
RESULT = "b74192e591a4c75cc92051a406b6e6e59151e0c35ad2e75346cf42790f2e2bf5"
PINS = {ext: (press["CURRENT"][ext][1], digest) for ext, digest in {
    ".apk": "d455c8276fb7691b8b8d0c063c702b0950426b912c8005fae07cfd62af3ab1ac",
    ".odex": "97e2fa76a490da8696119ef7754c48b3688db727ecf1bb7f4e9abead9586a70e",
    ".vdex": "1365261c2f94b5b569315b347c797090f564f3594c0801a37abf2e1a1108d448",
}.items()}


def inventory(folder):
    return base["inventory"](folder, PINS)


def stage(source, folder, output):
    """Publish only a complete, independently checked VM system copy."""
    check(not output.exists() and not output.is_symlink(), "Expected unused VM image path")
    files = inventory(folder)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        image = Path(tmp) / "system.img"
        with image.open("xb") as scratch:
            shutil.copyfileobj(source, scratch, length=4 << 20)
        check(base["digest"](image) == SOURCE_SYSTEM, "Wrong input VM system image")
        for path, (old, data) in files.items():
            image_tools["replace"](image, path, old, data, b"object_r:system_file:s0",
                                   same_blocks=True)
        subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        result = base["digest"](image)
        check(result == OUTPUT_SYSTEM, f"Unexpected VM system digest {result}")
        image.chmod(0o600)
        os.link(image, output)
    print("Verified J72t VM system", result)


def motion_dex(aosp, work, dex):
    check(hashlib.sha256(dex).hexdigest() == INPUT, "Unexpected Canvas launcher DEX")
    work.mkdir()
    (work / "input.dex").write_bytes(dex)
    java = aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java"
    external = aosp / "prebuilts/cmdline-tools/tools/lib/external/com"
    libs = os.pathsep.join(str(external / n) for n in (
        "android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar",
        "google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar",
        "google/guava/failureaccess/1.0.1/failureaccess-1.0.1.jar"))
    subprocess.run([java, "-Xmx1g", "-cp", libs, here / "LauncherMotion.java"],
                   cwd=work, check=True)
    result = (work / "result.dex").read_bytes()
    check(hashlib.sha256(result).hexdigest() == RESULT, "Unexpected motion DEX")
    return result


def build(system, aosp, current, output):
    press["inventory"](current, search=True, guard=True)

    def prepare(original, temp, dest):
        check(base["digest"](original) == base["BASE"], "Unexpected H4 launcher")
        apk = current / original.name
        with zipfile.ZipFile(apk) as package:
            dex = package.read("classes.dex")
        changes = {"classes.dex": motion_dex(aosp, temp / "motion", dex)}
        base["repack"](aosp, apk, temp, dest, changes, "testkey", base["CERT"])

    base["build_app"](system, aosp, output, base["REL"], prepare, inventory)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for name, fields in (("build", ("system", "aosp", "current", "output")),
                         ("stage", ("system", "bundle", "output"))):
        command = commands.add_parser(name)
        for arg in fields:
            command.add_argument(arg, type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.system.absolute(), args.aosp.absolute(), args.current.absolute(), args.output.absolute())
    else:
        check(args.system.is_file() and not args.system.is_symlink()
              and args.system.stat().st_size == 1409286144, "Expected VM system.img")
        with args.system.open("rb") as src:
            stage(src, args.bundle.absolute(), args.output.absolute())
