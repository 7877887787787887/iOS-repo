"""Check that virtual graphics cannot change the supplied native image."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

display = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))


def exercise(original, donor, manifest, overlays=None, home=False, system=None):
    prepare, digest = display["prepare"], display["digest"]
    original_digest = digest(original.read_bytes())
    start = Path.cwd()

    def extract(image, name):
        return subprocess.run(["debugfs", "-R", "cat " + name, image],
                              capture_output=True, check=True).stdout

    helpers = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
    if system is not None:
        props = helpers["rendering"](extract(system, "/system/build.prop"))
        enabled = helpers["early_gl"](props)
        assert enabled == props + b"debug.hwui.early_preload_gl_context=true\n"
        cached = helpers["early_gl"](props, cache_layers=True)
        assert cached == enabled + b"debug.sf.enable_layer_caching=true\n"
        for invalid in (cached, enabled, props.replace(b"skiagl\n", b"skiavk\n"), props[:-1]):
            try:
                helpers["early_gl"](invalid)
            except ValueError:
                continue
            raise AssertionError("Accepted unexpected preload profile")

    def reject(path, source, reason, **options):
        try:
            prepare(path, source, manifest, **options)
        except ValueError as error:
            if reason in str(error):
                return
            raise
        raise AssertionError(reason)

    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-staged-") as tmp:
        try:
            os.chdir(tmp)
            path = Path("fs/trial/vendor.img")
            path.parent.mkdir(parents=True)
            reject(original, donor, "Fallback overlay requires guarded H4 Settings", fallback=donor)
            reject(original, donor, "Log retention requires H4", retain_system=True)
            reject(original, donor, "disposable guest")
            path.symlink_to(original)
            reject(path, donor, "symlink")
            path.unlink()
            shutil.copyfile(original, path)
            os.link(path, "alias")
            reject(path, donor, "disposable guest")
            Path("alias").unlink()
            reject(path, original, "VM donor")
            result = prepare(path, donor, manifest, display_donor=overlays,
                             kms_allocator=home, home=home, tablet=home)
            for feature in ("bluetooth", "bluetooth_le"):
                xml = f"/etc/permissions/android.hardware.{feature}.xml"
                if not extract(original, xml) or extract(path, xml):
                    raise AssertionError("Incorrect simulated Bluetooth feature")
            if home:
                lib = "/lib64/libminigbm_gralloc.so"
                if digest(extract(path, lib)) != display["VM_ALLOCATOR"]:
                    raise AssertionError("Wrong VM allocator")
                marker = extract(path, "/etc/init/j72vm-clock.rc")
                if (b"on property:sys.boot_completed=1" not in marker or b"setprop" in marker
                        or b"J72VM-surfaceflinger-running" not in marker):
                    raise AssertionError("Wrong VM clock")
                if b"touchScreen" not in extract(path, "/usr/idc/J72t_VM_Touchscreen.idc"):
                    raise AssertionError("Missing direct input")
            if overlays:
                names = ["display", "idle", "minimum"]
                if home:
                    names.extend(["home", "previews"])
                for name in names:
                    file = f"J72tVm{name}.apk"
                    if extract(path, "/overlay/" + file) != (overlays / file).read_bytes():
                        raise AssertionError(file)
                if not home and extract(path, "/overlay/J72tVmhome.apk"):
                    raise AssertionError("Unrequested lockscreen change")
            expected = manifest.replace(original_digest.encode(), digest(path.read_bytes()).encode())
            if result != expected or result == manifest or digest(original.read_bytes()) != original_digest:
                raise AssertionError("Digest separation failed")
            cil = "/etc/selinux/vendor_sepolicy.cil"
            expected_policy = extract(original, cil) + (
                b"(allow surfaceflinger self (process (execmem)))\n"
                b"(allow bootanim self (process (execmem)))\n")
            if extract(path, cil) != expected_policy:
                raise AssertionError("VM policy has changes outside the two renderer domains")
            compiled = "/etc/selinux/precompiled_sepolicy"
            if not extract(original, compiled) or extract(path, compiled):
                raise AssertionError("Expected recompilation only in guest")
            properties = extract(path, "/build.prop").splitlines()
            for prop in (b"ro.hardware.vulkan=pastel", b"debug.hwui.renderer=skiagl",
                         b"debug.renderengine.backend=skiaglthreaded", b"ro.hw_timeout_multiplier=12"):
                if properties.count(prop) != 1:
                    raise AssertionError(prop)
            if [p for p in properties if b"security_patch" in p] != [
                    p for p in extract(original, "/build.prop").splitlines() if b"security_patch" in p]:
                raise AssertionError("VM altered patch declarations")
            reject(path, donor, "native vendor")
        finally:
            os.chdir(start)
    print("PASS isolated VM vendor and manifest, unmodified original, five negative controls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "donor", "manifest"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--overlays", type=Path)
    parser.add_argument("--system", type=Path)
    parser.add_argument("--home", action="store_true")
    args = parser.parse_args()
    exercise(args.original.resolve(), args.donor.resolve(), args.manifest.read_bytes(),
             args.overlays.resolve() if args.overlays else None, home=args.home, system=args.system)
