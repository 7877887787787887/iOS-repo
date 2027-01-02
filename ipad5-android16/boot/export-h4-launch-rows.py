"""J72t diagnostic package with scanline reuse during translucent app launches."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-scroll-tiles.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-launch-rows-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "f32988135dfc2ce0d46cd33c8fafb501664902ef02e3c2af3ba016ac9d3f6551"
INITRD = "b0fac37a95310db02733070f52bc73255b352018b19a71509b2b3dc05797ce21"
PREINIT = "9d013e69edaa0d27aeb21ca88853312b35abd6c2a4143a1aefe864dcd3272c3d"
LIST = "c59f64054e5f946b56edb8aee0c742cda10e9283ee10f1d87eea7602f5dbe467"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
vm = base["vm"]
COMPOSER = vm["DRIVERS"][vm["LAUNCH_ROWS"]]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934862, INITRD)
    specs["trial/images.sha256"] = (
        154, "1b31406df5dc9b9bafaf44eb7feee532ad2a9954adbd9e1a5e2bd9a36d4ccaa0")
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
    # policy, kernel and overlays from the verified 708 archive.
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
