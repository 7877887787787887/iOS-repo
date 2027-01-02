"""Build a J72t-only diagnostic package with the two-CPU display composer."""
import argparse
import os
from pathlib import Path
import runpy
import shutil

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-revalidate.py"))
vm = runpy.run_path(str(HERE / "derive-h4-motion-vm.py"))
feedback = runpy.run_path(str(HERE / "h4-feedback.py"))
tools, search, images = prior["tools"], prior["search"], prior["images"]
sha, check = search["sha"], prior["prior"]["check"]
PREFIX = "j72t-bands-diagnostic/"
SYSTEM = vm["GRID"].system
VENDOR = "f9d9ca1ac5e51465d73d8bb5ff9919c150319e6e5f833400544733215ee4cd02"
INITRD = "438bfb882ef6a68df55b344d96c9176fe20bda0effc3933ff8c4aec9ae6e4bde"
PREINIT = "9d20e0e89476e6006a7d27faedb69e11d1fb00df1e322a5a9d052f18fd383663"
LIST = "a2eee7549a1662e3cf1a28852536fe5cf673b88682dfebb5b46cc8797f818737"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
COMPOSER = vm["DRIVERS"][vm["BANDS"]]
RC = "6e75922e5fc6540b70c2be9b99e627dcc44f858049ec02a6b62e60b6fbd2ef27"
OVERLAYS = {
    "J72tVmLaunch.apk": "5e9fd1c4a5ea90548f5c3ec975c909e55eac7400e573c7e782ee8734e68905f4",
    "J72tVmSnapshots.apk": "027cee7f90682c3b40a1868ab020185ad7816340dc7802efc244feb45b610a5c",
    "J72tVmBluetoothDefaults.apk": "f199319971fde7773078581edeaf31b4202130d35ed6c074d2e2f8e370b619a5",
}


def inventory():
    specs = prior["inventory"]()
    specs["pair/system.img"] = (specs["pair/system.img"][0], SYSTEM)
    specs["pair/vendor.img"] = (specs["pair/vendor.img"][0], VENDOR)
    specs["trial/initrd"] = (14934867, INITRD)
    specs["trial/images.sha256"] = (
        154, "a9e0366afceb88e5c4ac61c95c09ae22033c39896e81bfe20fbfb771181a272b")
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


def remove_vm_log_hook(vendor, *, profile=vm["BANDS"]):
    """Restore the device init file in a verified private VM image copy."""
    check(profile in (vm["BANDS"], vm["SHADE"], vm["LIFT"]), "Unsupported diagnostic profile")
    path = "/etc/init/init.j72s.memory.rc"
    check(vendor.is_file() and not vendor.is_symlink() and vendor.stat().st_nlink == 1
          and images["digest"](vendor) == profile.vendor, "Expected private VM vendor")
    old = tools["debug"](vendor, "cat "+path)
    suffix = b"\n" + (HERE / "h4-history.rc").read_bytes().replace(b"\r\n",b"\n")
    check(old.endswith(suffix) and len(old) < 4096, "Unknown VM log setup")
    contents = old[:-len(suffix)]
    check(sha(contents) == RC, "Unexpected device memory policy")
    check(tools["debug"](vendor, "blocks "+path).split() == [b"10750"], "Unexpected rc block")
    with vendor.open("r+b") as f:
        f.seek(10750*4096)
        check(f.read(4096) == old.ljust(4096,b"\0"), "Unexpected rc data")
        f.seek(10750*4096)
        f.write(contents.ljust(4096,b"\0"))
    tools["debug"](vendor, f"sif {path} size {len(contents)}", write=True)
    check(tools["debug"](vendor, "cat "+path) == contents
          and b"object_r:vendor_configs_file:s0" in tools["debug"](vendor, "stat "+path),
          "Wrong init content or SELinux label")


def check_extracted(root, *, composer=COMPOSER, launch_overlay=OVERLAYS["J72tVmLaunch.apk"],
                    launcher_pins=feedback["PINS"]):
    vendor = root / "vendor"
    system = root / "system/system"
    expected = {
        vendor / prior["prior"]["HWC"][1:]: composer,
        vendor / "etc/init/init.j72s.memory.rc": RC,
        vendor / "build.prop": prior["prior"]["UPDATED"],
        system / "product/app/LatinIME/LatinIME.apk":
            "8d1dbd344a6cc348e47804b31dc5a20a1bec65c2782eb68343a1e12030ad21b1",
    }
    overlay = vendor / "overlay"
    check({p.name for p in overlay.iterdir()} == set(OVERLAYS), "Unexpected vendor overlays")
    expected.update({overlay / name: pin for name, pin in OVERLAYS.items()})
    expected[overlay / "J72tVmLaunch.apk"] = launch_overlay
    launcher = system / "system_ext/priv-app/Launcher3QuickStep"
    check(set(launcher_pins) == {".apk", ".odex", ".vdex"}, "Incomplete launcher pins")
    for ext, (_, pin) in launcher_pins.items():
        folder = launcher if ext == ".apk" else launcher / "oat/arm64"
        expected[folder / ("Launcher3QuickStep" + ext)] = pin
    for path, pin in expected.items():
        check(path.resolve() == path and path.is_file() and images["digest"](path) == pin,
              "Unexpected device component " + path.name)
    print("PASS compositor, memory policy, build properties, keyboard, launcher and resource overlays")


def assemble_device(source, system_image, vendor_image, output, *, profile,
                    vendor_digest, prefix, inventory, rebind, verify):
    def edit_pair(system, vendor):
        for current, replacement, target in ((system, system_image, SYSTEM),
                                             (vendor, vendor_image, profile.vendor)):
            check(replacement.is_file() and not replacement.is_symlink()
                  and replacement.stat().st_size == current.stat().st_size,
                  "Unexpected input image type or size")
            shutil.copyfile(replacement, current)
            check(images["digest"](current) == target, "Wrong image content")
        remove_vm_log_hook(vendor, profile=profile)
        check(images["digest"](vendor) == vendor_digest, "Unexpected vendor after restoring init")

    search["assemble"](source, output, {}, prior=prior, prefix=prefix, inventory=inventory,
                       rebind=rebind, verify=verify, edit_pair=edit_pair)


def build(source, system_image, vendor_image, output):
    assemble_device(source, system_image, vendor_image, output, profile=vm["BANDS"],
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
