"""J72t diagnostic package with verified tile reuse and earlier input buffer release."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-bar-blend.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-scroll-tiles-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "14817490cd04371a41b212748f47ba158bbea18b2b5963920105913a9f2f9a9d"
INITRD = "1c95d6bbf1348a82298b1f860c70eaf7e78e716b22434d9407576420039a64ff"
PREINIT = "346f5cd5d3044b0dcb589a442d5afcb127641628e00278d07e3903189656eae7"
LIST = "1126b9b973ff66b77be07ae5847f44b0a70aa5d155d5b21e0a3bc8ce7366cf02"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
vm = base["vm"]
COMPOSER = vm["DRIVERS"][vm["SCROLL_TILES"]]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934863, INITRD)
    specs["trial/images.sha256"] = (
        154, "0173d83394ca3adb0f647c0af1ac28f685da70dd43dfea52349d8ce81bb4518e")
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
    workspace = runpy.run_path(str(HERE / "export-h4-workspace.py"))
    base["check_extracted"](root, composer=COMPOSER, launch_overlay=OVERLAYS["J72tVmLaunch.apk"],
                            launcher_pins=workspace["wall"]["PLAIN_PINS"])


def build(source, composer, output):
    # Only transplant the executable. Keep the device's init file, memory
    # policy, kernel and overlays from the verified 694 archive.
    tools = base["tools"]
    driver = tools["verified"](composer, 335640, COMPOSER)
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
