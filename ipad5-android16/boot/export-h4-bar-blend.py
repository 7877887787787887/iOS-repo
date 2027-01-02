"""J72t diagnostic package with fast paths for transparent and opaque bar blocks."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-opaque.py"))
base, search, images = prior["base"], prior["search"], prior["images"]
PREFIX = "j72t-bar-blend-diagnostic/"
SYSTEM = prior["SYSTEM"]
VENDOR = "a895c436c4715cdafdf13d1a2f498930d94bf0b0438003792bcc87512ef89890"
INITRD = "aae2c13df5319c0de68d8950807d0e40767e9ec2f0d93cc06efc74849d3564ba"
PREINIT = "60adc72f7f4fe838d934495ed6763cdf3c827fd06ebf55eff1df63b5933cf9e5"
LIST = "98f2fdd6b1da24267655184edd2f9f0e9371eab54efe1787c2bd25a07a6a3f3e"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
vm = base["vm"]
COMPOSER = vm["DRIVERS"][vm["BAR_BLEND"]]
OVERLAYS = dict(prior["OVERLAYS"])


def inventory():
    specs = prior["inventory"]()
    specs["pair/vendor.img"] = (134217728, VENDOR)
    specs["trial/initrd"] = (14934846, INITRD)
    specs["trial/images.sha256"] = (
        154, "ff2093718e16b99c06f051362ec554344badf11983d03a429045def8c547c02f")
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
