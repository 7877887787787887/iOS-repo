"""Build a reduced-motion Quickstep for the private J72t Canvas VM."""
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
import zlib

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


HOME_RESULT = "d7d4a635a485efb656c78567558c23c6589ef17cd480268d6948e9155d2f3e14"
HOME_SYSTEM = "1b63a5894393ff89abfc0d11c0d633822ff5376458187fefecbf30819555a0ea"
HOME_PINS = {ext: (PINS[ext][1], digest) for ext, digest in {
    ".apk": "3f21fb889b9ee105919af97b5ae9511aee20bcfa59844a3150c175ae6d3922d7",
    ".odex": "37f00a979c85146fe6c409c7a8bfa85a439d1c92cdfde9f00ce80f3830784200",
    ".vdex": "90a17055163bed2cc77c84193aaa6382b02fc93482f0a54560cb4f8747964c1c",
}.items()}


DOCK_RESULT = "badde940c84060c8382ad919b2235380348bbfff1ee8809c8dd189918c9ef224"
DOCK_SYSTEM = "79c61830ab6c9886c16eb14ffc728a9cd2b6a95ef1bd7e916780afee2949a2ee"
DOCK_PINS = {ext: (PINS[ext][1], digest) for ext, digest in {
    ".apk": "39448ab5788ae5bf4e69398211c1bdc6706f48db94f339a13a53c385c1c1d4c7",
    ".odex": "49b1bc5a22f49957ccd991a3a96fe9b192095d967d6081cd7c56f0128728cf80",
    ".vdex": "68fb3f017fc3adf2b866658fe483019572ef24b163efa547a280ce4e56c6d181",
}.items()}


def shorten_dock(dex):
    """Change only the slow branch in getTaskbarToHomeDuration(ZZ)I."""
    check(hashlib.sha256(dex).hexdigest() == HOME_RESULT, "Expected the Home return build")
    method = bytes.fromhex("38010500130058020f00390005001300e8030f0013002c010f00")
    pos = 0x4d1888
    check(dex[pos:pos+len(method)] == method and dex.count(method) == 1, "Unexpected taskbar code")
    data = bytearray(dex)
    struct.pack_into("<H", data, pos+16, 200)
    data[12:32] = hashlib.sha1(data[32:]).digest()
    struct.pack_into("<I", data, 8, zlib.adler32(data[12:]))
    check(hashlib.sha256(data).hexdigest() == DOCK_RESULT, "Unexpected taskbar DEX")
    return bytes(data)


def inventory(folder, *, home=False, dock=False):
    pins = DOCK_PINS if dock else HOME_PINS if home else PINS
    return base["inventory"](folder, pins)


def stage(source, folder, output, *, home=False, dock=False):
    """Publish only a complete, independently checked VM system copy."""
    check(not output.exists() and not output.is_symlink(), "Expected unused VM image path")
    files = inventory(folder, home=home, dock=dock)
    expected = DOCK_SYSTEM if dock else HOME_SYSTEM if home else OUTPUT_SYSTEM
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        image = Path(tmp) / "system.img"
        with image.open("xb") as scratch:
            shutil.copyfileobj(source, scratch, length=4 << 20)
        check(base["digest"](image) == (OUTPUT_SYSTEM if home or dock else SOURCE_SYSTEM), "Wrong input VM system image")
        for path, (old, data) in files.items():
            image_tools["replace"](image, path, old, data, b"object_r:system_file:s0",
                                   same_blocks=True)
        subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        result = base["digest"](image)
        check(result == expected, f"Unexpected VM system digest {result}")
        image.chmod(0o600)
        os.link(image, output)
    print("Verified J72t VM system", result)


def motion_dex(aosp, work, dex, *, home=False):
    check(hashlib.sha256(dex).hexdigest() == (RESULT if home else INPUT), "Unexpected Canvas launcher DEX")
    work.mkdir()
    (work / "input.dex").write_bytes(dex)
    java = aosp / "prebuilts/jdk/jdk21/linux-x86/bin/java"
    external = aosp / "prebuilts/cmdline-tools/tools/lib/external/com"
    libs = os.pathsep.join(str(external / n) for n in (
        "android/tools/smali/smali-dexlib2/3.0.3/smali-dexlib2-3.0.3.jar",
        "google/guava/guava/32.0.1-jre/guava-32.0.1-jre.jar",
        "google/guava/failureaccess/1.0.1/failureaccess-1.0.1.jar"))
    subprocess.run([java, "-Xmx1g", "-cp", libs, here / "LauncherMotion.java", *(["--home"] if home else [])],
                   cwd=work, check=True)
    result = (work / "result.dex").read_bytes()
    check(hashlib.sha256(result).hexdigest() == (HOME_RESULT if home else RESULT), "Unexpected motion DEX")
    return result


def build(system, aosp, current, output, *, home=False, dock=False):
    if home or dock:
        inventory(current)
    else:
        press["inventory"](current, search=True, guard=True)

    def prepare(original, temp, dest):
        check(base["digest"](original) == base["BASE"], "Unexpected H4 launcher")
        apk = current / original.name
        with zipfile.ZipFile(apk) as package:
            dex = package.read("classes.dex")
        updated = motion_dex(aosp, temp / "motion", dex, home=home or dock)
        changes = {"classes.dex": shorten_dock(updated) if dock else updated}
        base["repack"](aosp, apk, temp, dest, changes, "testkey", base["CERT"])

    base["build_app"](system, aosp, output, base["REL"], prepare,
                      lambda dest: inventory(dest, home=home, dock=dock))


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for name, fields in (("build", ("system", "aosp", "current", "output")),
                         ("stage", ("system", "bundle", "output"))):
        command = commands.add_parser(name)
        mode = command.add_mutually_exclusive_group()
        mode.add_argument("--home", action="store_true", help="Add quick Home returns to the launch-only VM")
        mode.add_argument("--dock", action="store_true", help="Add quick Home returns and 200 ms dock to the launch-only VM")
        for arg in fields:
            command.add_argument(arg, type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.system.absolute(), args.aosp.absolute(), args.current.absolute(), args.output.absolute(),
              home=args.home, dock=args.dock)
    else:
        check(args.system.is_file() and not args.system.is_symlink()
              and args.system.stat().st_size == 1409286144, "Expected VM system.img")
        with args.system.open("rb") as src:
            stage(src, args.bundle.absolute(), args.output.absolute(), home=args.home, dock=args.dock)
