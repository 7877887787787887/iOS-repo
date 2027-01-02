"""J72t diagnostic package with direct composition of the lock screen and raised taskbar."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE / "export-h4-bands.py"))
vm, prior, search, images = base["vm"], base["prior"], base["search"], base["images"]
PREFIX = "j72t-lift-diagnostic/"
SYSTEM = vm["LIFT"].target_system
VENDOR = "e1a6fa3ad6bccf09cc2d5e1effbdca133b4a9cdca4f6a9c954d2434cd217affa"
INITRD = "44260bc11934af58f4d8d69856ecf43e155de3bd833c87bce9dad3da79389f2f"
PREINIT = "5f30592cb2ca77a5eb2fa617391fe7e292070d60f88592f05883f30e57bbe87b"
LIST = "187ac93da2ac7d957ce752eb956587869c9a8a428d0da8306206d9c70cf41f46"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
COMPOSER = vm["DRIVERS"][vm["LIFT"]]
OVERLAYS = base["OVERLAYS"]


def inventory():
    specs = base["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934861, INITRD)
    specs["trial/images.sha256"] = (
        154, "2c33ad0fe64df62088984ba8a1d8fa7736dbf7649af0c297ba9f4eabdab9cc24")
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
    base["assemble_device"](source, system_image, vendor_image, output, profile=vm["LIFT"],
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
