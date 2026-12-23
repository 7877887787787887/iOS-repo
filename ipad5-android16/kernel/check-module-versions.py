#!/usr/bin/env python3
"""Check J72t NVMe and vendor ARM64 module import CRCs against their kernel build."""
import argparse
import json
from pathlib import Path
import struct


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def imports(data):
    require(len(data) >= 64 and data[:6] == b"\x7fELF\x02\x01" and
            data[16:20] == b"\x01\x00\xb7\x00", "Expected ARM64 ELF relocatable object")
    start, = struct.unpack_from("<Q", data, 40)
    size, count, strings_index = struct.unpack_from("<HHH", data, 58)
    require(size == 64 and 0 < strings_index < count and start + size * count <= len(data),
            "Invalid ELF section table")

    def section(index):
        offset, length = struct.unpack_from("<QQ", data, start + index * size + 24)
        require(offset + length <= len(data), "Truncated ELF section")
        return data[offset:offset + length]

    strings = section(strings_index)
    tables = []
    for i in range(count):
        offset, = struct.unpack_from("<I", data, start + i * size)
        require(offset < len(strings), "Invalid ELF section name")
        if strings.startswith(b"__versions\0", offset):
            tables.append(section(i))
    require(len(tables) == 1 and tables[0] and len(tables[0]) % 64 == 0,
            "Missing or invalid basic module version table")
    result = {}
    for crc, raw in struct.iter_unpack("<Q56s", tables[0]):
        name, terminator, _ = raw.partition(b"\0")
        require(name and terminator and crc <= 0xffffffff, "Malformed module version record")
        symbol = name.decode("ascii")
        require(symbol not in result, "Duplicate import " + symbol)
        result[symbol] = crc
    return result


def check(build, early, vendor):
    config = set((build / ".config").read_text().splitlines())
    require({"CONFIG_ARM64_16K_PAGES=y", "CONFIG_MODVERSIONS=y",
             "CONFIG_BASIC_MODVERSIONS=y"} <= config, "Expected versioned J72t 16 KiB kernel")
    exports = {}
    for line in (build / "Module.symvers").read_text().splitlines():
        crc, name, *_ = line.split()
        require(name not in exports, "Duplicate export " + name)
        exports[name] = int(crc, 16)
    require(any(exports.values()), "Kernel has no versioned exports")
    storage = sorted(early.rglob("*.ko"))
    require(sorted(x.name for x in storage) == ["nvme-core.ko", "nvme.ko"],
            "Expected exactly the two J72t early NVMe modules")
    drivers = sorted(vendor.glob("*.ko"))
    require(drivers, "Missing vendor modules")
    counts = {}
    for path in storage + drivers:
        require(path.name not in counts and not path.is_symlink(), "Unexpected module " + path.name)
        try:
            symbols = imports(path.read_bytes())
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
        for symbol, crc in symbols.items():
            require(exports.get(symbol) == crc, f"{path.name}: missing or mismatched export {symbol}")
        counts[path.name] = len(symbols)
    return counts


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("build", "early", "vendor"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.build, args.early, args.vendor), indent=2))
