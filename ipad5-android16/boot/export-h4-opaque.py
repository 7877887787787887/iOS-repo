"""J72t diagnostic package with direct composition of raised bars over opaque windows."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-workspace.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-opaque-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "555e3c7f044654fddcbc72c6f1b02adc5842b85d398295b0c259467437a425d4"
INITRD = "9f83a61d6467d0aafec869955111444462897bb2aea59d4e876a60019835b592"
PREINIT = "440915bac7674eb23e88d3c3df42e0ea010a5a0ec24ddd201f7700dc969bd3db"
LIST = "d46cc8aa10941ac2ce558f97cb0b19bcc9cd1906b4e81ddd8b61618cf6f37f78"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
vm = base["vm"]
COMPOSER = vm["DRIVERS"][vm["OPAQUE"]]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934882, INITRD)
    specs["trial/images.sha256"] = (
        154, "03598ff04ed62fa0daeffc10563d8185f09f76fd3d44b2030831e67ae41a7bfe")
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
                            launcher_pins=prior["wall"]["PLAIN_PINS"])


def build(source, composer, output):
    # Only transplant the executable. Keep the device's init file, memory
    # policy, kernel and overlays from the verified workspace archive.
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
