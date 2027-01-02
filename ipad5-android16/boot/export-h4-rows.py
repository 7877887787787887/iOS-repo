"""J72t diagnostic package with a scanline cache for Home composition."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-fade.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-rows-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "b239f38315283b78504d33cc032f05a0d27fdcb5782927f1fd8102984819d68f"
INITRD = "ee40d88bf99427225c704511dd10ca09a4de64f252b5e015294b5d6a8aef7280"
PREINIT = "e77fa3af7ee22bd742fe539bcc3620517f0429447e491329d24829167d187d53"
LIST = "51b5632fa370e35839d63ea7c0bce4103dd5a8d0e985dfbbeeed281ec1eb826e"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
vm = base["vm"]
COMPOSER = vm["DRIVERS"][vm["ROWS"]]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934848, INITRD)
    specs["trial/images.sha256"] = (
        154, "0cc7f72ca416e4f4d34f5e5d9c851e423962e11aa8cd787526111a34a2298fc4")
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


def build(source, composer, output):
    # Only transplant the executable. Keep the device's init file, memory
    # policy, kernel and overlays from the verified short-fade archive.
    tools = base["tools"]
    driver = tools["verified"](composer, 319256, COMPOSER)
    edit = runpy.run_path(str(HERE / "responsive-images.py"))

    def install(system, vendor):
        edit["update"](vendor, "/bin/hw/android.hardware.composer.hwc3-service.drm",
                       "hal_graphics_composer_default_exec", prior["COMPOSER"],
                       lambda _: driver, mode="0755")

    search["assemble"](source, output, {}, prior=prior, prefix=PREFIX, inventory=inventory,
                       rebind=rebind, verify=verify, edit_pair=install)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "composer", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.composer, args.output)
    else:
        verify(args.archive)
