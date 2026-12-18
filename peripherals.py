"""Prepare the device modules and optional, locally supplied N94 firmware."""

from pathlib import PurePosixPath
import stat
import struct


MODULES = (
    "apple-z2", "brcmfmac", "brcmfmac-wcc", "hci_uart", "bnep", "hidp", "rfcomm", "apple-h4isp",
)
TOUCH_FIRMWARE = "N94.mtprops"
TOUCH_CALIBRATION = "N94.cal.bin"
WIFI_FIRMWARE = "brcm/brcmfmac4330.bin"
SGX_FIRMWARE = "apple/sgx543.fw"
SGX_EVENT = "apple/n94-sgx/gl-event.pds"
FIRMWARE = (TOUCH_FIRMWARE, TOUCH_CALIBRATION, WIFI_FIRMWARE, SGX_FIRMWARE, SGX_EVENT)


def platform_entries(platform, platform_path):
    def read(name):
        return platform.extractfile(platform_path + name).read()

    dependencies = dict(line.split(":", 1) for line in read("modules.dep").decode().splitlines())
    module_paths = {PurePosixPath(name).stem: name for name in dependencies}
    selected = {}

    def include(name):
        if name not in selected:
            selected[name] = dependencies[name]
            for dependency in dependencies[name].split():
                include(dependency)

    for module in MODULES:
        include(module_paths[module])

    release = PurePosixPath(platform_path).name
    destination = f"lib/modules/{release}/"
    for module in selected:
        yield destination + module, stat.S_IFREG | 0o644, read(module)
    dep_text = "".join(f"{name}:{deps}\n" for name, deps in selected.items())
    yield destination + "modules.dep", stat.S_IFREG | 0o644, dep_text.encode()
    for name in ("modules.alias", "modules.builtin", "modules.softdep"):
        yield destination + name, stat.S_IFREG | 0o644, read(name)

    for name in ("regulatory.db", "regulatory.db.p7s"):
        data = platform.extractfile("usr/lib/firmware/" + name).read()
        yield "lib/firmware/" + name, stat.S_IFREG | 0o644, data


def firmware_entries(directory):
    available = {name: (directory / name).read_bytes() for name in FIRMWARE if (directory / name).is_file()}
    if not available:
        raise ValueError("No recognized N94 peripheral firmware files in the supplied directory")
    touch, calibration, wifi = TOUCH_FIRMWARE, TOUCH_CALIBRATION, WIFI_FIRMWARE
    if (touch in available) != (calibration in available):
        raise ValueError("Supply both N94.mtprops and the calibration from this phone as N94.cal.bin")
    if touch in available and (not available[touch] or len(available[calibration]) != 1024):
        raise ValueError("Expected a nonempty touch firmware and 1024-byte N94 touch calibration")
    if wifi in available:
        trx = available[wifi]
        if len(trx) < 28 or trx[:4] != b"HDR0" or struct.unpack_from("<I", trx, 24)[0] == 0:
            raise ValueError("Expected a Broadcom USB TRX with NVRAM for this N94 radio variant")
    if (SGX_FIRMWARE in available) != (SGX_EVENT in available):
        raise ValueError("Supply both the N94 SGX543 microkernel and the N94 3D event program")
    if SGX_FIRMWARE in available:
        microkernel = available[SGX_FIRMWARE]
        if len(microkernel) < 64 or microkernel[:12] != b"SGX543FW\x01\x00\x00\x00" or len(available[SGX_EVENT]) != 168:
            raise ValueError("Expected SGX543FW version 1 and a 168-byte N94 3D event program")
        yield "lib/firmware/apple/n94-sgx/pack.txt", stat.S_IFREG | 0o644, (
            b"pds 0x98956000\nimg 0x98956000 gl-event.pds\n"
        )
    for name, data in available.items():
        yield "lib/firmware/" + name, stat.S_IFREG | 0o600, data


def color_bars():
    colors = (0xFFFFFF, 0xFFFF00, 0x00FFFF, 0x00FF00, 0xFF00FF, 0xFF0000, 0x0000FF, 0)
    row = b"".join(struct.pack("<I", color | 0xFF000000) * 80 for color in colors)
    return row * 960
