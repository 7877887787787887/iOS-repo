"""J72t diagnostic package with a pre-scaled launcher background."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-rows.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-workspace-diagnostic/"
wall = runpy.run_path(str(HERE / "h4-native-wall.py"))
SYSTEM = prior["vm"]["PLAIN"].target_system
VENDOR = prior["VENDOR"]
INITRD = "2168a9557e628bf8305cf6fefc2bec25fbe65ee24e1f3424295f4da2d63126c2"
PREINIT = "cc289743e1a9ea3c72b6cf99712cf372723a42f9e83982389b619ffa2c2fa4d3"
LIST = "d1db87eb45e7733af7c121291965c2ce4e0407768dc09889f9d8044fb870527e"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
COMPOSER = prior["COMPOSER"]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/system.img"] = (specs["pair/system.img"][0], SYSTEM)
    specs["trial/initrd"] = (14934831, INITRD)
    specs["trial/images.sha256"] = (
        154, "2462c8dcf397e5479dffede8b169a8a5c7dcc1e79a051afce89e5fd2369f78c0")
    specs["trial/SHA256SUMS"] = (470, LIST)
    return specs


def check_trial(trial, original=None):
    search["check_trial"](trial, original, system=SYSTEM, vendor=VENDOR, initrd=INITRD,
                          preinit=PREINIT, stage=STAGE)


def rebind(trial):
    search["rebind"](trial, prior=prior, system=SYSTEM, vendor=VENDOR, stage=STAGE,
                     validate=check_trial)


def verify(archive):
    search["verify"](archive, prefix=PREFIX, inventory=inventory, validate=check_trial)


def check_extracted(root):
    base["check_extracted"](root, composer=COMPOSER, launch_overlay=OVERLAYS["J72tVmLaunch.apk"],
                            launcher_pins=wall["PLAIN_PINS"])


def build(source, launcher, output):
    # Require all three uninstrumented launcher files. Retain the original device vendor.
    updates = wall["inventory"](launcher, plain=True)
    search["assemble"](source, output, updates, prior=prior, prefix=PREFIX, inventory=inventory,
                       rebind=rebind, verify=verify)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "launcher", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.launcher, args.output)
    else:
        verify(args.archive)
