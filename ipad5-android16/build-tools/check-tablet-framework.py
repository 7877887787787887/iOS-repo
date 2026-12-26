#!/usr/bin/env python3
"""Compare a tablet APK's DEX references with two Android framework jars.

Read-only. A reference may be optional or supplied by a different jar. This
test does not establish that a given code path is reached at runtime.
"""
import argparse
import json
from pathlib import Path
import re
import struct
import zipfile


def dex_types(data):
    if data[:4] != b"dex\n" or data[4:8] not in (b"035\0", b"037\0", b"038\0", b"039\0", b"040\0"):
        raise ValueError("Expected a single standard DEX file")

    def table(offset, stride):
        count, start = struct.unpack_from("<II", data, offset)
        if start + count * stride > len(data):
            raise ValueError("Truncated DEX table")
        return [struct.unpack_from("<I", data, i)[0]
                for i in range(start, start + count * stride, stride)]

    def descriptor(pos):
        # Skip the encoded UTF-16 length. Class descriptors here use ASCII.
        for i in range(pos, pos + 5):
            if data[i] < 128:
                start = i + 1
                return data[start:data.index(0, start)].decode("ascii", "backslashreplace")
        raise ValueError("Invalid DEX string length")

    strings = table(56, 4)
    types = [descriptor(strings[i]) for i in table(64, 4)]
    defined = {types[i] for i in table(96, 32)}
    return {t.lstrip("[") for t in types}, defined


def classes(path):
    references, definitions = set(), set()
    with zipfile.ZipFile(path) as archive:
        files = [entry for entry in archive.infolist()
                 if re.fullmatch(r"classes\d*\.dex", entry.filename)]
        if not files or sum(entry.file_size for entry in files) > 256 << 20:
            raise ValueError(f"Missing or oversized DEX set in {path}")
        for entry in files:
            refs, defs = dex_types(archive.read(entry))
            references.update(refs)
            definitions.update(defs)
    return references - definitions, definitions


def compare(app, donor, target):
    external, _ = classes(app)
    _, original = classes(donor)
    _, current = classes(target)
    only_in_donor = sorted((external & original) - current)
    return {"external_types_in_donor_framework": len(external & original),
            "absent_from_target_framework": len(only_in_donor),
            "descriptors": only_in_donor}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("apk", "donor_framework", "target_framework"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.apk, args.donor_framework, args.target_framework), indent=2))
