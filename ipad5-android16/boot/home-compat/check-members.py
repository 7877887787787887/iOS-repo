#!/usr/bin/env python3
"""Check direct sem* methods and sem* or SEM_* fields on Android classes.

Read-only inventory. This covers the platform API list, not extension jars,
reflection, method dispatch, permissions or code path reachability.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import zipfile


def references(data):
    if data[:8] not in (b"dex\n035\0", b"dex\n037\0", b"dex\n038\0", b"dex\n039\0", b"dex\n040\0"):
        raise ValueError("Unsupported DEX format")

    def table(offset, fmt):
        count, start = struct.unpack_from("<II", data, offset)
        row = struct.Struct("<" + fmt)
        end = start + count * row.size
        if end > len(data):
            raise ValueError("Truncated DEX table")
        return row.iter_unpack(memoryview(data)[start:end])

    def string(i):
        for pos in range(i, i + 5):
            if data[pos] < 128:
                start = pos + 1
                return data[start:data.index(0, start)].decode("ascii", "backslashreplace")
        raise ValueError("Bad DEX string")

    strings = [string(i) for i, in table(56, "I")]
    types = [strings[i] for i, in table(64, "I")]
    prototypes = list(table(72, "III"))
    for owner, proto, name in table(88, "HHI"):
        if not types[owner].startswith("Landroid/") or not strings[name].startswith("sem"):
            continue
        _, ret, pos = prototypes[proto]
        args = ""
        if pos:
            count, = struct.unpack_from("<I", data, pos)
            if pos + 4 + 2 * count > len(data):
                raise ValueError("Truncated DEX parameter list")
            args = "".join(types[t] for t in struct.unpack_from(f"<{count}H", data, pos + 4))
        yield f"{types[owner]}->{strings[name]}({args}){types[ret]}"
    for owner, field_type, name in table(80, "HHI"):
        if types[owner].startswith("Landroid/") and strings[name].startswith(("SEM_", "sem")):
            yield f"{types[owner]}->{strings[name]}:{types[field_type]}"


def inventory(apk, api):
    members = set()
    with zipfile.ZipFile(apk) as archive:
        dex = [e for e in archive.infolist() if re.fullmatch(r"classes\d*\.dex", e.filename)]
        if not dex or sum(e.file_size for e in dex) > 256 << 20:
            raise ValueError("Missing or oversized DEX set")
        for entry in dex:
            members.update(references(archive.read(entry)))
    present = set()
    with api.open("r", encoding="utf-8") as source:
        for line in source:
            signature = line.partition(",")[0].rstrip()
            if signature in members:
                present.add(signature)
    return {"method_refs": sum("(" in m for m in members),
            "field_refs": sum("(" not in m for m in members),
            "listed": sorted(present), "unlisted": sorted(members - present)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("api_csv", type=Path)
    args = parser.parse_args()
    print(json.dumps(inventory(args.apk, args.api_csv), indent=2))
