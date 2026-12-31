"""Pin the ARM64 compiler, H4 wakeup paths and optional USB country labels."""
from hashlib import sha256
from pathlib import Path
import subprocess
import sys

BASE = "64b3b9f9d43c02fb5f255c90f74b22f6ce94e5d7a5431ee5801ad553b479b0d8"
COMPILED = "eabf50183ca4932ff491ff3a29deb022a8d056b145cfd0a75d64e12fcf8aef3e"
SECILC = "1fdad4c2fa937c52906a0169041deb07ff3f505262478f77fca55ace1ca4fa4f"
LABELED = "2d113a02c847e9b6a54791bed3b0077156fccb5e969f7a42d08427da60d5d9a2"
POLICY = "1b290433f7fa7023ba6cc33e7468552b4b6543923f5189a4a6e052cead924be3"
# These are the canonical kobject paths in the specific QEMU fixture.
# gpio-keys (wakeup0) and virtual sources already have matching labels.
NODES = (
    "/devices/w1_bus_master99/01-000000000000/power_supply/battery/wakeup1",
    "/devices/platform/soc/20a110000.i2c/i2c-99/99-003c/vm-charger/power_supply/lightning/wakeup2",
    "/devices/platform/soc/20e200080.backlight/wakeup/wakeup3",
    "/devices/platform/3f000000.pcie/pci0000:00/0000:00:02.0/usb1/1-1/wakeup/wakeup4",
)
CIL = "".join(f'(genfscon sysfs "{path}" (u object_r sysfs_wakeup ((s0) (s0))))\n'
              for path in NODES).encode()


INPUT_LABELS = "e5af00870f5e1695cbccfa10381dd414ed45ddcbb1b07b75ac22e0aded2f4a00"
INPUT_POLICY = "96e3171c31797d669d2ce6c9abb81e6e7e31e231037416c992c8dcaa1e3b6a3c"
# The two fixed QEMU devices on the isolated H4 USB controller.
HID_NODES = tuple(
    "/devices/platform/3f000000.pcie/pci0000:00/0000:00:02.0/usb1/"
    f"1-{n}/1-{n}:1.0/0003:0627:0001.000{n}/country" for n in (1, 2)
)
HID_CIL = b"""(type vendor_sysfs_j72vm_country)
(roletype object_r vendor_sysfs_j72vm_country)
(typeattributeset fs_type (vendor_sysfs_j72vm_country))
(typeattributeset sysfs_type (vendor_sysfs_j72vm_country))
(allow system_server_202504 vendor_sysfs_j72vm_country (file (open read getattr)))
""" + "".join(f'(genfscon sysfs "{path}" (u object_r vendor_sysfs_j72vm_country ((s0) (s0))))\n'
              for path in HID_NODES).encode()


def verify(data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError("Unexpected wakeup policy input or output")


def replacement(source, compiled, path, *, hid=False):
    verify(source, BASE)
    verify(compiled, COMPILED)
    verify(source + CIL, LABELED)
    if not path.is_absolute() or path.is_symlink() or not path.is_file() or path.stat().st_size > 1 << 20:
        raise ValueError("Expected compiled H4 VM policy")
    payload = path.read_bytes()
    vendor = source + CIL
    if hid:
        vendor += HID_CIL
        verify(vendor, INPUT_LABELS)
    verify(payload, INPUT_POLICY if hid else POLICY)
    return vendor, payload


def build(base, qemu, linker, libs, output, *, hid=False):
    verify((base / "secilc").read_bytes(), SECILC)
    source = (base / "vendor.new").read_bytes()
    verify(source, BASE)
    if not source.endswith(b"\n") or any(path.encode() in source for path in NODES):
        raise ValueError("Conflicting wakeup labels")
    output.mkdir(mode=0o700)
    for variant in ("reference", "input" if hid else "wake"):
        vendor = output / ("vendor." + variant)
        vendor.write_bytes(source if variant == "reference" else source + CIL + (HID_CIL if hid else b""))
        compiled = output / ("compiled." + variant)
        inputs = ("m", "system_ext", "system_ext_m", "product", "product_m", "pub")
        subprocess.run([qemu, "-E", "LD_LIBRARY_PATH=" + str(libs), linker, base / "secilc",
                        base / "plat.new", "-m", "-M", "true", "-G", "-c", "30",
                        *(base / item for item in inputs), vendor, base / "genfs",
                        "-o", compiled, "-f", "/dev/null"], cwd=output, check=True)
        if variant == "reference":
            verify(compiled.read_bytes(), COMPILED)
        else:
            verify(vendor.read_bytes(), INPUT_LABELS if hid else LABELED)
            verify(compiled.read_bytes(), INPUT_POLICY if hid else POLICY)
        print(variant, sha256(vendor.read_bytes()).hexdigest(), sha256(compiled.read_bytes()).hexdigest())


if __name__ == "__main__":
    hid = sys.argv[1:2] == ["--vm-input"]
    if len(sys.argv) != 6 + int(hid):
        sys.exit("Expected [--vm-input] SERVICE_POLICY QEMU_AARCH64 LINKER64 BIONIC_LIB64 NEW_PRIVATE_OUTPUT")
    build(*(Path(item).resolve() for item in sys.argv[1 + int(hid):]), hid=hid)
