#!/usr/bin/env python3
"""Read-only J72t kexec prerequisites. Never load a kernel or modify boot state."""
import gzip
import shutil
import struct
from pathlib import Path

dt = Path("/proc/device-tree")
failures = []

def check(label, ok):
    print("PASS" if ok else "BLOCK", label)
    if not ok:
        failures.append(label)

def ranges(node):
    data = node.read_bytes()
    if not data or len(data) % 16:
        raise ValueError(node)
    return [(start, start + size) for start, size in struct.iter_unpack(">QQ", data)]

check("board", (dt / "compatible").read_bytes().split(b"\0")[:2] == [b"apple,j72t", b"apple,s8003"])
config = gzip.open("/proc/config.gz", "rt").read().splitlines()
check("file handoff enabled", "CONFIG_KEXEC_FILE=y" in config and
      Path("/proc/sys/kernel/kexec_load_disabled").read_text().strip() == "0")
check("no existing kernel staged", Path("/sys/kernel/kexec_loaded").read_text().strip() == "0")
check("kexec utility present", shutil.which("kexec") is not None)
image = gzip.open("linux").read()
offset, size, flags = struct.unpack_from("<QQQ", image, 8)
check("ARM64 little-endian 16K Image", image[56:60] == b"ARMd" and flags & 7 == 4 and size >= len(image))
ram = [span for reg in dt.glob("memory@*/reg") for span in ranges(reg)]
hmb = dt / "reserved-memory/nvme-hmb@0"
(start, end), = ranges(hmb / "reg")
check("live 18 MiB NVMe reservation outside advertised RAM",
      start > 0 and end - start == 18 << 20 and (hmb / "no-map").exists() and
      bool(ram) and all(b <= start or a >= end for a, b in ram))
needed = offset + size + Path("initrd").stat().st_size + (2 << 20)
check("RAM bank size for kernel, initrd and DTB (capacity only)",
      any(b - ((a + 0x1fffff) & ~0x1fffff) >= needed for a, b in ram))
for part in ("system", "vendor"):
    path = Path("/j72t-android") / (part + ".img")
    check(str(path), path.is_file() and not path.is_symlink() and not path.parent.is_symlink())
print("No kernel loaded. Physical recovery and handoff tests still required.")
raise SystemExit(bool(failures))
