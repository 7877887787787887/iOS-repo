"""Rebuild the exact split Android 16 boot policy with J72t driver definitions."""
from pathlib import Path
import hashlib
import os
import runpy
import subprocess
import sys

images = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
check = images["check"]
digest = images["digest"]
PLAT = "c3390caf754eb7924b638c9f1a156336e80391fae12afbccb56ba01faa790883"
VENDOR = "ea3374f8aff27fc31182006fbcab685d3af9b762943fd16e5a865e5d4f1400a9"
POLICY = "7567fd9b9e5514c7ef33ad08bb0ce5c7779f5c268da45db23d462efbd6323cce"
PROPS = "23b4c9970cba956f188054ecf71016186f8fa0aeba823537d945b7454516ee1d"
BASE = b"(class system (ipc_info syslog_read syslog_mod syslog_console module_request module_load ))"
TARGET = BASE.replace(b"module_load ", b"module_load firmware_load ")
MESA = b"vendor.mesa. u:object_r:vendor_j72t_mesa_prop:s0 prefix string\n"


def mapping(plat, aliases):
    return hashlib.sha256(plat + aliases).hexdigest().encode() + b"\n"


def changes(plat, vendor, props):
    check(plat.count(BASE) == 1 and b"vendor.mesa." not in props, "Conflicting platform property")
    addition = Path(__file__).with_name("j72t-boot-policy.cil.inc").read_bytes().replace(b"\r\n", b"\n")
    return plat.replace(BASE, TARGET), vendor + b"\n" + addition, props + b"\n" + MESA


def build(pair, qemu, linker, libs, output, service=False):
    check(not output.exists() and not output.is_symlink(), "Use a new private output")
    check(all(x.is_absolute() for x in (pair, qemu, linker, libs, output)), "Use absolute paths")
    system, vendor = pair / "system.img", pair / "vendor.img"
    check(digest(system) == images["READY_SYSTEM"] and digest(vendor) == images["READY_VENDOR"],
          "Unexpected source image")
    output.mkdir(mode=0o700)
    os.chdir(output)

    def read(img, name):
        return subprocess.run(["debugfs", "-R", "cat " + name, img], check=True, capture_output=True).stdout

    def take(img, name, dest, pin=None):
        data = read(img, name)
        check(data and (pin is None or hashlib.sha256(data).hexdigest() == pin), "Unknown " + name)
        Path(dest).write_bytes(data)
        return data

    take(system, "/system/bin/secilc", "secilc")
    Path("secilc").chmod(0o700)
    root = "/system/etc/selinux/"
    pl = take(system, root + "plat_sepolicy.cil", "plat", PLAT)
    m = take(system, root + "mapping/202504.cil", "m")
    check(mapping(pl, m) == read(system, root + "plat_sepolicy_and_mapping.sha256"),
          "Platform digest mismatch")
    take(system, root + "plat_sepolicy_genfs_202504.cil", "genfs")
    for part in ("system_ext", "product"):
        take(system, f"/{part}/etc/selinux/{part}_sepolicy.cil", part)
        take(system, f"/{part}/etc/selinux/mapping/202504.cil", part + "_m")
    take(vendor, "/etc/selinux/plat_pub_versioned.cil", "pub")
    ve = take(vendor, "/etc/selinux/vendor_sepolicy.cil", "vendor", VENDOR)
    props = take(vendor, "/etc/selinux/vendor_property_contexts", "props", PROPS)
    check(read(vendor, "/etc/selinux/precompiled_sepolicy.plat_sepolicy_and_mapping.sha256") == mapping(pl, m),
          "Stale vendor digest")
    pl2, ve2, props2 = changes(pl, ve, props)
    if service:
        fragment = Path(__file__).with_name("j72t-service-policy.cil.inc").read_bytes()
        ve2 += b"\n" + fragment.replace(b"\r\n", b"\n")
        check(b"vendor.minigbm." not in props2, "Allocator property already defined")
        props2 += b"vendor.minigbm.debug u:object_r:vendor_j72t_gbm_prop:s0 exact string\n"
    for name, contents in (("plat.new", pl2), ("vendor.new", ve2), ("props.new", props2),
                           ("hash.new", mapping(pl2, m))):
        Path(name).write_bytes(contents)
    for suffix in ("", ".new"):
        subprocess.run([qemu, "-E", "LD_LIBRARY_PATH=" + str(libs), linker, output / "secilc",
                        "plat" + suffix, "-m", "-M", "true", "-G", "-c", "30", "m",
                        "system_ext", "system_ext_m", "product", "product_m", "pub",
                        "vendor" + suffix, "genfs", "-o", "compiled" + suffix, "-f", "/dev/null"], check=True)
        result = digest(Path("compiled" + suffix))
        if not suffix:
            check(result == POLICY, "The Android toolchain did not reproduce the base policy")
        print("PASS Android policy", suffix or "reference", result, flush=True)


if __name__ == "__main__":
    service = sys.argv[1:2] == ["--service"]
    if service:
        del sys.argv[1]
    if len(sys.argv) != 6:
        raise SystemExit("Expected PAIR QEMU_AARCH64 LINKER64 BIONIC_LIB64 NEW_OUTPUT")
    build(*(Path(p).absolute() for p in sys.argv[1:]), service=service)
