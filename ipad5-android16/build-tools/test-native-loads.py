"""Exercise the 16 KiB ELF checks against a private vendor image in memory."""
from io import BytesIO
from pathlib import Path
import runpy
import struct
import sys

from dissect.extfs import ExtFS

audit = runpy.run_path(str(Path(__file__).with_name("check-native-firmware.py")))
check = audit["check_loads"]
name = "/lib64/hw/vulkan.j72s.so"
with open(sys.argv[1], "rb") as stream:
    data = audit["read"](ExtFS(stream), name)
if not check(BytesIO(data), name):
    raise AssertionError("Vulkan driver was skipped")
table, = struct.unpack_from("<Q", data, 32)
stride, count = struct.unpack_from("<HH", data, 54)
load = next(pos for pos in range(table, table + count * stride, stride)
            if struct.unpack_from("<I", data, pos)[0] == 1)
for offset, fmt, value, expected in (
        (18, "H", 62, "ARM64"),
        (32, "Q", len(data), "Truncated"),
        (load + 48, "Q", 4096, "alignment"),
        (load + 48, "Q", 24576, "alignment"),
        (load + 16, "Q", struct.unpack_from("<Q", data, load + 16)[0] + 1, "alignment"),
        (load + 32, "Q", len(data) + 1, "range")):
    altered = bytearray(data)
    struct.pack_into("<" + fmt, altered, offset, value)
    try:
        check(BytesIO(altered), name)
    except ValueError as error:
        if expected not in str(error):
            raise
    else:
        raise AssertionError("Accepted invalid " + expected)
print("PASS native Vulkan driver and six ELF rejection controls")
