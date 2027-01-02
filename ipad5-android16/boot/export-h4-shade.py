"""J72t diagnostic package with direct composition of the lock-screen layers."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE / "export-h4-bands.py"))
vm, prior, search, images = base["vm"], base["prior"], base["search"], base["images"]
PREFIX = "j72t-shade-diagnostic/"
SYSTEM = vm["SHADE"].target_system
VENDOR = "6ab927cab9aa33273cab382b294ab53f1e43944c6c86bd6bc403cb73ade96f83"
INITRD = "527ba3297a3660df9feffef6e3518c97d6db54e4973f8c7ff2c535b4004fd113"
PREINIT = "2d71c3894ff6e605f62d6763b9b7987c6095c591994016a99519328ac4c36173"
LIST = "72746d16b6421eadf6f18aa3ca4673edc3e2624c80e80bf86df25fd020e7f112"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
COMPOSER = vm["DRIVERS"][vm["SHADE"]]
OVERLAYS = base["OVERLAYS"]


def inventory():
    specs = base["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934847, INITRD)
    specs["trial/images.sha256"] = (
        154, "b9f83346fce3d285e290e57bea84fef7f9996cea21cd6569a11058a6d51ed1d4")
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
    base["check_extracted"](root, composer=COMPOSER)


def build(source, system_image, vendor_image, output):
    base["assemble_device"](source, system_image, vendor_image, output, profile=vm["SHADE"],
                            vendor_digest=VENDOR, prefix=PREFIX, inventory=inventory,
                            rebind=rebind, verify=verify)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "system", "vendor", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.system, args.vendor, args.output)
    else:
        verify(args.archive)
