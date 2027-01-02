"""Assemble the offline J72t panel trial from the complete device preopt archive."""
import argparse
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
prior = runpy.run_path(str(HERE / "export-h4-preopt.py"))
motion = runpy.run_path(str(HERE / "h4-motion.py"))
search, images = prior["search"], prior["images"]
check, sha = prior["check"], search["sha"]
PREFIX = "j72t-panel-diagnostic/"
SYSTEM = "38fa239fbd5fa8cb57b881029152d312aa35ebb7889423294c76ba89ef89614a"
VENDOR = "0ed6a8711edd26593160e38528747c4934f4af22658db71f01e5612491d70038"
INITRD = "6e61bb1453fd02771a1b3c6b2b4dd37edd913be3ce6c6e590e86d86b98b5aa75"
PREINIT = "8b61065600652273ae8b49ff9b2fb23799f7a1a3b560a5a6c4725ddc4bc97723"
STAGE = "j72t-android-stage-" + SYSTEM[:8] + "-" + VENDOR[:8]
LIST = "d1aac18a1a734bcbe834e4506e813cc3bce834540616e2d0d58cb439ba4bfa9e"
COMPOSER = "f2a76f4ebe66beeffb6b35d8028383c49533c8307aa38d85f85bd39dbad9fcfb"
PRIOR_COMPOSER = "fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8"
HWC = "/bin/hw/android.hardware.composer.hwc3-service.drm"
PROP = "49288292a170314691e9ad658ad1578002589245e531a8ba8cef676a7f2dfefb"
UPDATED = "2ed6f3b7c1afe38f23787e4db22d36b46401f507b17dff9d171dd317c3710c3d"


def inventory():
    specs = prior["inventory"]()
    for name, digest in (("pair/system.img", SYSTEM), ("pair/vendor.img", VENDOR)):
        specs[name] = (specs[name][0], digest)
    specs["trial/initrd"] = (14934849, INITRD)
    specs["trial/images.sha256"] = (
        154, "213c68288a0e8ba512c5bef1d931ea161893a191672b824a7f8b5353ddc10393")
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


def launcher(bundle):
    # The device archive still has the guarded search launcher. Verify the
    # final three outputs and require their original device inputs, skipping
    # the intermediate VM-only launcher image.
    files = motion["inventory"](bundle, dock=True)
    pins = motion["press"]["CURRENT"]
    return {name: (pins[Path(name).suffix][1], data) for name, (_, data) in files.items()}


def pressure(body):
    check(sha(body) == PROP and b"ro.lmk.delay_monitors_until_boot" not in body,
          "Unexpected device build properties")
    result = body + b"\nro.lmk.delay_monitors_until_boot=true\n"
    check(sha(result) == UPDATED, "Unexpected pressure configuration")
    return result


def check_extracted(root, *, composer=COMPOSER):
    vendor = root / "vendor"
    apk = root / "system/system/system_ext/priv-app/Launcher3QuickStep"
    expected = {vendor / HWC[1:]: composer, vendor / "build.prop": UPDATED}
    for suffix, (_, pin) in motion["DOCK_PINS"].items():
        folder = apk if suffix == ".apk" else apk / "oat/arm64"
        expected[folder / ("Launcher3QuickStep" + suffix)] = pin
    for path, pin in expected.items():
        check(path.resolve() == path and path.is_file() and images["digest"](path) == pin,
              "Wrong panel component " + path.name)
    print("PASS device ADBE composer, pressure property and Quickstep APK, ODEX and VDEX")


def build(source, bundle, composer, output):
    tools = motion["image_tools"]
    binary = tools["verified"](composer, 319240, COMPOSER)

    def edit_pair(system, vendor):
        check(images["digest"](system) == SYSTEM, "Unexpected Quickstep update")
        images["update"](vendor, HWC, "hal_graphics_composer_default_exec",
                         PRIOR_COMPOSER, lambda _: binary, mode="0755")
        # Keep the original 0600 property inode and its SELinux context.
        data = pressure(tools["debug"](vendor, "cat /build.prop"))
        vendor.chmod(0o600)
        try:
            tools["replace"](vendor, "/build.prop", PROP, data, b"object_r:vendor_file:s0",
                             same_blocks=True)
        finally:
            vendor.chmod(0o400)

    search["assemble"](source, output, launcher(bundle), prior=prior, prefix=PREFIX,
                       inventory=inventory, rebind=rebind, verify=verify, edit_pair=edit_pair)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    create = modes.add_parser("build")
    for name in ("source", "bundle", "composer", "output"):
        create.add_argument(name, type=Path)
    modes.add_parser("verify").add_argument("archive", type=Path)
    args = parser.parse_args()
    if args.mode == "build":
        build(args.source, args.bundle.absolute(), args.composer, args.output)
    else:
        verify(args.archive)
