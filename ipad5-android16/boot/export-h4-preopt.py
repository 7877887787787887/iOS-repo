"""Build J72t trial 620 offline with earlier sensor discovery and APEX preopt."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
startup = runpy.run_path(str(HERE / "export-h4-startup.py"))
preopt = runpy.run_path(str(HERE / "h4-apex-preopt.py"))
search, images = startup["search"], startup["images"]
package, check = startup["package"], startup["check"]
PREFIX = "j72t-preopt-diagnostic/"
SYSTEM = "8d94cb5db86c89b92377730154f05e7a6cda166158b946507c77ff1e55dfbd45"
VENDOR = "694312eb12dbeb4887de3e00bda6337f7bb48282b2e642ac213bc3b57d1fec9a"
INITRD = "ac2ad69ae11a84cbd41cb0b4a6348acd2d6f26fa679f551b64196431c0181d94"
PREINIT = "4eb155922a39daed0eeb694d9785f2d5085402de4f748e246b19440b87ab62e9"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
RC = "/etc/init/android.hardware.sensors-service.j72s.rc"
RC_OLD = "5e8dcab1ea4cc21e55f7a8ee6ef0d74268fb330d93648ff8a4f5f3cff45103a6"
RC_NEW = "248a59055639f056969226ade6f579aaaf18200af7e0833a76041d96b06b5d91"


def inventory():
    specs = startup["inventory"]()
    for name, pin in (("pair/system.img", SYSTEM), ("pair/vendor.img", VENDOR)):
        specs[name] = (specs[name][0], pin)
    specs["trial/initrd"] = (14934868, INITRD)
    specs["trial/images.sha256"] = (
        154, "66be415db8356bb4b9f8d7a752d7d7f652248847fa7470c772ec8bfa7daa2a3a")
    specs["trial/SHA256SUMS"] = (
        470, "fdc56e1f3e78b10b2663687224aa9741e62c51ee46a27b890e49721d7b9eb585")
    return specs


def check_trial(trial, original=None):
    search["check_trial"](trial, original, system=SYSTEM, vendor=VENDOR, initrd=INITRD,
                          preinit=PREINIT, stage=STAGE)


def rebind(trial):
    search["rebind"](trial, prior=startup, system=SYSTEM, vendor=VENDOR, stage=STAGE, validate=check_trial)


def verify(archive):
    search["verify"](archive, prefix=PREFIX, inventory=inventory, validate=check_trial)


def earlier(body):
    # Driver loading runs synchronously on init. Keep the original HAL class,
    # user, groups, discovery window and restart behavior.
    check(startup["sha"](body) == RC_OLD, "Unknown sensors service definition")
    result = body + b"\non early-fs\n    start vendor.sensors-hal-j72s\n"
    check(startup["sha"](result) == RC_NEW, "Unexpected sensor start trigger")
    return result


def build(source, bundle, output):
    def edit_pair(system, vendor):
        preopt["install"](system, bundle)
        images["update"](vendor, RC, "vendor_configs_file", RC_OLD, earlier)

    search["assemble"](source, output, {}, prior=startup, prefix=PREFIX, inventory=inventory,
                       rebind=rebind, verify=verify, edit_pair=edit_pair)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "bundle", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.bundle, args.output)
    else:
        verify(args.archive)
