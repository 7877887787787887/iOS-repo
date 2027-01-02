"""J72t diagnostic package with repeated-row optimization for app launch overlays."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-opaque.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-flat-fade-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "4a1a9588f487b73fc62700b3124b6f50bf33627c0f404a18e1fe28927f48234b"
INITRD = "51b0adcfa27d7cfb7a6e2805ba351fb0c60869850a4f3e46666d8c9675d7d8f6"
PREINIT = "1cdc063e1408aa10231b1670ff774b0bb412f390c6d6d6e46eb51c422c13605e"
LIST = "3a976b76ccba2d49b5ab324afde657482b6e506f71a5de16a33bf164fe211d31"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
vm = base["vm"]
COMPOSER = vm["DRIVERS"][vm["FLAT_FADE"]]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934845, INITRD)
    specs["trial/images.sha256"] = (
        154, "4cd2992153a97eddba720886428c4a03ce5062405c96fb40499f3d56354a8101")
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
                            launcher_pins=prior["prior"]["wall"]["PLAIN_PINS"])


def build(source, composer, output):
    # Only transplant the executable. Keep the device's init file, memory
    # policy, kernel and overlays from the verified 674 archive.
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
