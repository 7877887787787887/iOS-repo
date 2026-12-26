#!/usr/bin/env python3
"""Offline DEX linkage inventory for the private J72t Home experiment."""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import tempfile
import zipfile


def dex(data, application):
    if data[:4] != b"dex\n" or data[4:8] not in (b"035\0", b"037\0", b"038\0", b"039\0", b"040\0"):
        raise ValueError("Unsupported DEX")

    def table(offset, fmt):
        count, pos = struct.unpack_from("<II", data, offset)
        row = struct.Struct("<" + fmt)
        end = pos + row.size * count
        if end > len(data):
            raise ValueError("Truncated DEX")
        return row.iter_unpack(memoryview(data)[pos:end])

    def number(pos):
        value = 0
        for shift in range(0, 35, 7):
            byte = data[pos]
            pos += 1
            value |= (byte & 127) << shift
            if not byte & 128:
                return value, pos
        raise ValueError("Invalid ULEB128")

    def string(pos):
        _, start = number(pos)
        return data[start:data.index(0, start)].decode("utf-8", "backslashreplace")

    def type_list(pos):
        if pos == 0:
            return []
        size, = struct.unpack_from("<I", data, pos)
        if pos + 4 + 2 * size > len(data):
            raise ValueError("Truncated type list")
        return [types[t] for t in struct.unpack_from(f"<{size}H", data, pos + 4)]

    strings = [string(p) for p, in table(56, "I")]
    types = [strings[i] for i, in table(64, "I")]
    prototypes = ["(" + "".join(type_list(p)) + ")" + types[r] for _, r, p in table(72, "III")]
    fields = [(types[c], strings[n] + ":" + types[t]) for c, t, n in table(80, "HHI")]
    methods = [(types[c], strings[n] + prototypes[t]) for c, t, n in table(88, "HHI")]
    definitions = {}
    for owner, _, base, interfaces, _, _, pos, _ in table(96, "8I"):
        parents = ([] if base == 0xffffffff else [types[base]]) + type_list(interfaces)
        declarations = []
        definitions[types[owner]] = (parents, declarations)
        if not pos:
            continue
        sizes = []
        for _ in range(4):
            size, pos = number(pos)
            sizes.append(size)
        for kind, count in enumerate(sizes):
            index = 0
            for _ in range(count):
                delta, pos = number(pos)
                index += delta
                _, pos = number(pos)
                if kind >= 2:
                    _, pos = number(pos)
                actual, member = (fields if kind < 2 else methods)[index]
                if actual != types[owner]:
                    raise ValueError("Wrong declaring class")
                declarations.append(member)
    refs = []
    if application:
        refs = [c + "->" + m for c, m in fields + methods if c.startswith("L")]
        refs.extend(t.lstrip("[") for t in types if t.lstrip("[").startswith("L"))
    return definitions, refs


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def load(path, cache, app):
    sha = digest(path)
    key = f"v1-{'app' if app else 'lib'}-{sha}.json.gz"
    target = cache / key
    if target.is_file():
        with gzip.open(target, "rt") as stream:
            return sha, json.load(stream), True
    classes, refs = {}, set()
    with zipfile.ZipFile(path) as archive:
        entries = [e for e in archive.infolist() if re.fullmatch(r"classes\d*\.dex", e.filename)]
        if not entries or sum(e.file_size for e in entries) > 256 << 20:
            raise ValueError(f"Missing or oversized DEX in {path}")
        for entry in entries:
            definitions, symbols = dex(archive.read(entry), app)
            classes.update(definitions)
            refs.update(symbols)
    result = [classes, sorted(refs), len(entries)]
    with tempfile.NamedTemporaryFile(dir=cache, delete=False) as temp:
        with gzip.open(temp, "wt", compresslevel=2) as stream:
            json.dump(result, stream, separators=(",", ":"))
    os.replace(temp.name, target)
    return sha, result, False


def resolve(classes, owner, member):
    pending = [owner]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen or name not in classes:
            continue
        seen.add(name)
        parents, members = classes[name]
        if member in members:
            return name
        if not member.startswith(("<init>(", "<clinit>(")):
            pending.extend(parents)
    return None


def scan(apk, libraries, cache):
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    inputs, classes, duplicates = [], {}, set()
    hits = 0
    for path in [*libraries, apk]:
        sha, (defs, refs, count), cached = load(path, cache, path == apk)
        hits += cached
        inputs.append(dict(name=path.name, sha256=sha, dex=count, classes=len(defs)))
        duplicates.update(classes.keys() & defs.keys())
        for name, (parents, members) in defs.items():
            classes.setdefault(name, (parents, set(members)))
    missing = {k: [] for k in ("classes", "methods", "fields", "members_on_missing_classes")}
    totals = dict(classes=0, methods=0, fields=0)
    inherited = 0
    for item in refs:
        owner, _, member = item.partition("->")
        kind = "classes" if not member else ("methods" if "(" in member else "fields")
        totals[kind] += 1
        if owner not in classes:
            missing["members_on_missing_classes" if member else "classes"].append(item)
        elif member:
            declared = resolve(classes, owner, member)
            if not declared:
                missing[kind].append(item)
            elif declared != owner:
                inherited += 1
    return dict(inputs=inputs, cache_hits=hits, references=totals, inherited=inherited,
                duplicate_classes=sorted(duplicates), counts={k: len(v) for k, v in missing.items()},
                missing=missing)


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("--cache", required=True, type=Path)
    parser.add_argument("libraries", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps(scan(args.apk, args.libraries, args.cache), indent=2))
