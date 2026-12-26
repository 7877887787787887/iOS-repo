#!/usr/bin/env python3
"""Compare launcher permission requests with Android and launcher declarations."""
import argparse
from collections import Counter
import csv
from pathlib import Path
import re
import subprocess


LEVELS = {0: "normal", 1: "dangerous", 2: "signature", 3: "signatureOrSystem", 4: "internal"}


def declared(tree):
    permissions = {}
    for block in re.split(r"(?m)^\s*E: ", tree):
        if not block.startswith("permission ("):
            continue
        name = re.search(r'android:name\([^)]*\)="([^"]+)"', block)
        flag = re.search(r"android:protectionLevel\([^)]*\)=(0x[0-9a-fA-F]+)", block)
        if not name or ("android:protectionLevel" in block and not flag):
            raise ValueError("Unrecognized permission declaration")
        permissions[name[1]] = int(flag[1], 16) if flag else 0
    if not permissions:
        raise ValueError("No permission declarations found")
    return permissions


def compare(requests, platform, own):
    names = sorted(set(re.findall(r"(?m)^uses-permission(?:-sdk-\d+)?: name='([^']+)'", requests)))
    if not names:
        raise ValueError("Missing uses-permission records")
    for name in names:
        if not re.fullmatch(r"[\w.]+", name):
            raise ValueError("Unexpected permission name")
        source = "Android" if name in platform else "Home" if name in own else "other or absent"
        level = platform.get(name, own.get(name))
        if level is None:
            yield name, source, "unknown", "", ""
        else:
            yield name, source, LEVELS.get(level & 15, "unknown"), hex(level), bool(level & 16)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("framework_res", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--aapt2", default="out-j72t/host/linux-x86/bin/aapt2")
    args = parser.parse_args()

    def dump(*params):
        return subprocess.check_output([args.aapt2, "dump", *params], text=True)

    android, launcher = (declared(dump("xmltree", f, "--file", "AndroidManifest.xml"))
                         for f in (args.framework_res, args.apk))
    rows = list(compare(dump("permissions", args.apk), android, launcher))
    with args.output.open("w", newline="", encoding="utf-8-sig") as out:
        writer = csv.writer(out)
        writer.writerow(["Permission requested", "Declared by", "Base protection", "Flags", "Privileged flag"])
        writer.writerows(rows)
    print(len(rows), "distinct requests", Counter((r[1], r[2]) for r in rows))
