"""Build the offline J72t startup trial from the verified physical search archive."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
search = runpy.run_path(str(HERE / "export-h4-search.py"))
package, images = search["package"], search["images"]
check, sha = search["check"], search["sha"]
PREFIX = "j72t-startup-diagnostic/"
SYSTEM = "e37230ab046381eea38867ba4a26e9c3a8338922870cd9eb8ecdc62fab935c08"
INITRD = "8fb2d50338aa4e2d701ac3e0d4f7ddeb76e748c4eea56af2c11d0f5075b95e04"
PREINIT = "ca09b8bba059466352927dca2493e91bab4724508bf12714edc3e7c39e5c60f3"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + package["VENDOR"][:8]
FILES = {
    "/system/apex/com.android.extservices.capex": (
        "2fdd4e49083d4659091e7e94432e9db8545f20e8d14e5cb603dc7e6479fd4587",
        "7e56684ac42d962923e94304523099ecd9f8efa976ad503570b366d9f9212314"),
    "/system/apex/com.android.healthfitness.apex": (
        "674cbcc0f3d8f758703c9b3ad85209d25c2eddf711ca479805a82af47ffff07f",
        "7700683d8a584d3831144bd1e72dc3688c579957d0bda2dcf61771eaf947b8ef"),
    "/system/product/app/DeskClock/oat/arm64/DeskClock.odex": (
        "977cf67423737c263439a13bde1b75d5a5a39753f17fb0d074d17c2994d6420a",
        "925c6bb05f1360519fa1b8d0a451c24e9b4000f53df66a7d45a7f0246c12e34b"),
}


def inventory():
    specs = search["inventory"]()
    specs["pair/system.img"] = (specs["pair/system.img"][0], SYSTEM)
    specs["trial/initrd"] = (14934891, INITRD)
    specs["trial/images.sha256"] = (
        154, "ad10675d87bccde41cd67a289a4005926208b0e06b5882e6b36e4c8d953e9fd5")
    specs["trial/SHA256SUMS"] = (
        470, "f31b584057482c7884b764172ca71ee9ef1be3020869242526af34171b2084f2")
    return specs


def check_trial(trial, original=None):
    search["check_trial"](trial, original, system=SYSTEM, initrd=INITRD, preinit=PREINIT, stage=STAGE)


def rebind(trial):
    search["rebind"](trial, prior=search, system=SYSTEM, stage=STAGE, validate=check_trial)


def verify(archive):
    search["verify"](archive, prefix=PREFIX, inventory=inventory, validate=check_trial)


def changes(extservices, health, clock):
    updates = {}
    for file, (path, (old, new)) in zip((extservices, health, clock), FILES.items(), strict=True):
        check(file.is_file() and not file.is_symlink() and file.stat().st_size < 20 << 20,
              "Expected a regular startup artifact")
        content = file.read_bytes()
        check(sha(content) == new, "Wrong startup artifact for " + path)
        updates[path] = (old, content)
    return updates


def build(source, extservices, health, clock, output):
    check(not os.path.lexists(output) and output.parent.is_dir(), "Expected unused output path")
    search["assemble"](source, output, changes(extservices, health, clock), prior=search,
                       prefix=PREFIX, inventory=inventory, rebind=rebind, verify=verify)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "extservices", "health", "clock", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.extservices, args.health, args.clock, args.output)
    else:
        verify(args.archive)
