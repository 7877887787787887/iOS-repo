"""Build a separate Android 16 J72t software rendering trial for the real ADBE panel."""
from pathlib import Path
import hashlib
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

here = Path(__file__).parent
img = runpy.run_path(str(here / "responsive-images.py"))
base = runpy.run_path(str(here / "policy-images.py"))
pins = runpy.run_path(str(here / "bind-pvr-recovery.py"))
check, sha, update = img["check"], img["digest"], img["update"]
DRIVER = "6a29cffd058ebfdf16245a0d73d66eba12cafe0652b70f64ed70d88420e4f580"
UPDATES = {
    "vendor_sepolicy.cil": ("vendor.new", "64b3b9f9d43c02fb5f255c90f74b22f6ce94e5d7a5431ee5801ad553b479b0d8"),
    "vendor_property_contexts": ("props.new", "79ed4b71e972c88e99e938c3cd8a04b0b75a3c07f1721d7b0258b5d1828a8483"),
    "precompiled_sepolicy": ("compiled.new", "eabf50183ca4932ff491ff3a29deb022a8d056b145cfd0a75d64e12fcf8aef3e"),
}


def rendering(props):
    old = b"debug.renderengine.backend=skiavkthreaded\n"
    check(props.count(old) == 1 and b"debug.hwui.renderer=" not in props
          and b"service.sf.prime_shader_cache=" not in props, "Conflicting renderer")
    return props.replace(old, b"debug.renderengine.backend=skiaglthreaded\n"
                         b"debug.hwui.renderer=skiagl\nservice.sf.prime_shader_cache=0\n")


def driver_prop(props):
    old = b"ro.hardware.vulkan=j72s\n"
    check(props.count(old) == 1 and b"ro.hardware.egl=angle\n" in props
          and b"ro.product.vendor.device=j72t-port\n" in props, "Unexpected vendor")
    return props.replace(old, b"ro.hardware.vulkan=pastel\n")


def effects(data):
    # The real audio APEX reports this one optional effect is not packaged.
    lines = [line for line in data.splitlines(keepends=True) if b'erasersw' in line]
    check(len(lines) == 2 and b'path="liberasersw.so"' in lines[0] and b'name="eraser"' in lines[1],
          "Unexpected effect definition")
    fixed = data.replace(lines[0], b"").replace(lines[1], b"")
    ET.fromstring(fixed)
    return fixed


def contexts(data):
    pvr = br"/vendor/lib64/hw/vulkan\.j72s\.so u:object_r:same_process_hal_file:s0"
    check(data.count(pvr) == 1 and b"pastel" not in data, "Unexpected Vulkan context")
    return data.replace(pvr, pvr + b"\n" + pvr.replace(b"j72s", b"pastel"))


def install_driver(vendor, driver):
    check(driver.is_file() and not driver.is_symlink() and sha(driver) == DRIVER, "Unexpected ARM64 ICD")
    target = "/lib64/hw/vulkan.pastel.so"
    vendor = vendor.resolve()
    check(vendor.is_file() and not vendor.is_symlink() and vendor.stat().st_nlink == 1, "Not a private copy")
    vendor.chmod(0o600)
    with tempfile.TemporaryDirectory(dir=vendor.parent) as tmp:
        def run(*args, data=None):
            return subprocess.run(args, input=data, cwd=tmp, check=True, capture_output=True).stdout
        check(not run("debugfs", "-R", "stat " + target, vendor), "Conflicting driver")
        # Keep the physical PowerVR HAL in the image for separate diagnostics.
        run("resize2fs", vendor, "128M")
        check(vendor.stat().st_size == 128 << 20, "Wrong geometry")
        (Path(tmp) / "icd").write_bytes(driver.read_bytes())
        (Path(tmp) / "context").write_bytes(b"u:object_r:same_process_hal_file:s0\0")
        cmds = ["set_current_time @1798420000", f"write icd {target}",
                f"sif {target} mode 0100644", f"sif {target} uid 0", f"sif {target} gid 0",
                f"ea_set -f context {target} security.selinux"]
        for field in ("atime", "mtime", "ctime", "crtime"):
            cmds.extend([f"sif {target} {field} @1798420000", f"sif {target} {field}_extra 0"])
        run("debugfs", "-w", "-f", "-", vendor, data=("\n".join(cmds) + "\n").encode())
        vendor.chmod(0o400)
        run("debugfs", "-R", f"ea_get -f check {target} security.selinux", vendor)
        check((Path(tmp) / "check").read_bytes() == (Path(tmp) / "context").read_bytes(), "Incorrect context")
        check(hashlib.sha256(run("debugfs", "-R", "cat " + target, vendor)).hexdigest() == DRIVER,
              "ICD readback failed")
        run("e2fsck", "-fn", vendor)


def create(pair, driver, policy, output):
    check(not output.exists() and not output.is_symlink(), "Use a new output")
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        root = Path(scratch) / "pair"
        root.mkdir(mode=0o700)
        system, vendor = root / "system.img", root / "vendor.img"
        for dst, pin in ((system, pins["FW_SYSTEM"]), (vendor, pins["FW_VENDOR"])):
            src = pair / dst.name
            check(src.is_file() and not src.is_symlink(), "Regular file required")
            shutil.copyfile(src, dst)
            check(sha(dst) == pin, "Wrong source image")
        install_driver(vendor, driver)
        update(system, "/system/build.prop", "system_file",
               "78844e728ff186afed30efaa9d81f4e55d6081698b9b41ffbbfe678471e7bb45", rendering, mode="0600")
        update(vendor, "/build.prop", "vendor_file",
               "811f9e9e5ca2341ed077dd1269bd98bd343120853dc484c427a3359cacc8931e", driver_prop, mode="0600")
        update(vendor, "/etc/audio_effects_config.xml", "vendor_configs_file",
               "38bde6b4786586d4b4146a0fc8891072eb00bb200a53225ff788fcf08b392350", effects)
        update(vendor, "/etc/selinux/vendor_file_contexts", "vendor_configs_file",
               "1c219a77ec8e59a40aa699fa6a8bd0d64f482f43740cda5b889c7f0c3799f313", contexts)
        for name, (file, pin) in UPDATES.items():
            content = (policy / file).read_bytes()
            check(hashlib.sha256(content).hexdigest() == pin, "Bad policy " + file)
            update(vendor, "/etc/selinux/" + name, "vendor_configs_file", base["PINS"][file], lambda _: content)
        for path in (system, vendor):
            print(path.name, sha(path))
        root.rename(output)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 5:
        raise SystemExit("Expected ORIGINAL_PAIR ARM64_SWIFTSHADER POLICY_OUTPUT NEW_PAIR")
    create(*(Path(x).absolute() for x in sys.argv[1:]))
