#!/usr/bin/env python3
"""Check a J72t GPT snapshot with Orchard's local, read-only installer layout rules."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tomllib
import uuid


LAYOUT_SHA256 = "3726972fc719a539be2958052750895ab64de846d75de0e6b86329938fe9b958"


def require(valid, reason):
    if not valid:
        raise ValueError(reason)


def rules(release):
    profile = tomllib.loads((release / "devices/j72t/device.toml").read_text())
    require(profile["device"]["profile"] == "j72t"
            and profile["device"]["apple_products"] == ["iPad6,12"]
            and profile["match"]["dfu"] == {"chip": 0x8003, "board": 0x12}
            and profile["kernel"]["platform"] == "apple-16k"
            and profile["kernel"]["dtb"] == "s8003-j72t", "Unexpected Orchard device profile")
    source = release / "src/orchard/install_layout.py"
    data = source.read_bytes()
    require(hashlib.sha256(data).hexdigest() == LAYOUT_SHA256, "Unreviewed Orchard layout version")
    module = {"__name__": "orchard_layout"}
    exec(compile(data, str(source), "exec", dont_inherit=True), module)
    return module["options"]


def inspect(snapshot, options):
    require(snapshot["compatible"][:2] == ["apple,j72t", "apple,s8003"], "Wrong live board")
    table = snapshot["partitiontable"]
    require(table["device"] == "/dev/nvme0n1" and table["label"] == "gpt"
            and table["unit"] == "sectors", "Expected internal GPT")
    sector, cursor, last = table["sectorsize"], table["firstlba"], table["lastlba"]
    require(all(type(x) is int for x in (sector, cursor, last)) and sector in (512, 4096)
            and 1 < cursor < last and table["partitions"], "Invalid disk geometry")
    free, parts = [], []
    for number, p in enumerate(sorted(table["partitions"], key=lambda x: x["start"]), 1):
        start, size = p["start"], p["size"]
        require(type(start) is int and type(size) is int and start >= cursor
                and size > 0 and start + size <= last + 1, "Overlapping or invalid partition")
        if start > cursor:
            free.append(dict(start=cursor, blocks=start-cursor))
        parts.append(dict(start=start, blocks=size, number=number, type=str(uuid.UUID(p["type"]))))
        cursor = start + size
    if cursor <= last:
        free.append(dict(start=cursor, blocks=last+1-cursor))
    layout = dict(disk=dict(table="gpt", sector=sector), partitions=parts, free=free)
    choices = options(layout)
    return dict(board="j72t", existing_partitions_preserved=len(parts),
                unallocated_bytes=sum(g["blocks"] for g in free)*sector,
                orchard_free_ranges_bytes=[item.bytes(sector) for item in choices if item.kind == "free"],
                excluded_replacements=sum(item.kind == "replace" for item in choices),
                install_authorized=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="Trusted local Orchard release tree")
    args = parser.parse_args()
    try:
        result = inspect(json.load(sys.stdin), rules(args.release))
        print(json.dumps(result, indent=2))
        sys.exit(0 if result["orchard_free_ranges_bytes"] else 2)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        sys.exit(f"Layout rejected: {exc}")
