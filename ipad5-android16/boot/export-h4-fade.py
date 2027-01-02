"""J72t diagnostic package with the shorter SystemUI splash fade."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-lift.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-fade-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "938aff52b4b1230cafb3b8d3a821ac15eaf5191aa67f3f8ecc04dce5ca063761"
INITRD = "d159db81c25b112cda8e861b2d1fe87488c341df00aa2d05c5e6037c75c598ce"
PREINIT = "fea8b2323ec444e0f9806594483b8fa265fc786cdb4e4371e30d5abb6365425b"
LIST = "31b665d231859a2c0ca4c1223a47be38e50183457ca03a510fb6cd3e4cafc0ea"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
COMPOSER = prior["COMPOSER"]
OVERLAYS = dict(prior["OVERLAYS"])
OVERLAYS["J72tVmLaunch.apk"] = "24a9147897c903f7b5c5ba76a6c45f251eae650b2ea37c21cac52e8fbb7c1a06"


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934862, INITRD)
    specs["trial/images.sha256"] = (
        154, "23920c25cf276680dd429717fe28f393a4368730dccba060d6cc496d304ab56b")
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
    base["check_extracted"](root, composer=COMPOSER, launch_overlay=OVERLAYS["J72tVmLaunch.apk"])


def build(source, overlay, output):
    # Start with the complete verified device archive. Never copy a VM
    # vendor, its memory policy or its additional graphics properties.
    name = "J72tVmLaunch.apk"
    tools = base["tools"]
    apk = tools["verified"](overlay, 8339, OVERLAYS[name])

    def install(system, vendor):
        tools["replace"](vendor, "/overlay/"+name, prior["OVERLAYS"][name],
                         apk, b"u:object_r:vendor_overlay_file:s0", same_blocks=True)

    search["assemble"](source, output, {}, prior=prior, prefix=PREFIX, inventory=inventory,
                       rebind=rebind, verify=verify, edit_pair=install)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "overlay", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.overlay, args.output)
    else:
        verify(args.archive)
