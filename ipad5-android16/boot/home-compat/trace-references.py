#!/usr/bin/env python3
"""Index the launcher instructions using the unresolved references from scan-j72t."""
import argparse
import collections
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile


HEADER = re.compile(rb"\|\[[a-f0-9]+\] ([^:]+):(\S+)")
USE = re.compile(rb"\|[a-f0-9]+: ([a-z0-9/-]+) .*? (L[^; ]+;)(?:\.([^: ]+):(\S+))? // (method|field|type)@")


def instructions(lines, wanted):
    callers = collections.defaultdict(collections.Counter)
    caller = None
    for line in lines:
        if b"|[" in line:
            head = HEADER.search(line)
            caller = (head[1] + b":" + head[2]).decode(errors="replace") if head else None
            continue
        if not caller or b" // " not in line:
            continue
        m = USE.search(line)
        if not m:
            continue
        owner = m[2].decode(errors="replace")
        if owner not in wanted:
            continue
        symbol = owner
        if m[3]:
            name = m[3].decode(errors="replace")
            descriptor = m[4].decode(errors="replace")
            symbol += "->" + name + (":" if m[5] == b"field" else "") + descriptor
        where = caller + " " + m[1].decode()
        callers[symbol][where] += 1
        if symbol != owner:
            callers[owner][where] += 1
    return {name: dict(items) for name, items in callers.items()}


def trace(apk, report, cache, tool):
    with apk.open("rb") as f:
        digest = hashlib.file_digest(f, "sha256").hexdigest()
    if report["inputs"][-1]["sha256"] != digest:
        raise ValueError("Scan belongs to a different launcher")
    missing = report["missing"]
    symbols = {name for group in missing.values() for name in group}
    policy = report.get("platform_policy") or {}
    symbols.update(item["reference"] for group in policy.get("findings", {}).values() for item in group)
    owners = {name.partition("->")[0] for name in symbols}
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    path = cache / f"calls-v2-{digest}.json"
    data = json.loads(path.read_text()) if path.is_file() else {"owners": [], "calls": {}}
    reuse = owners.issubset(data["owners"])
    if not reuse:
        owners.update(data["owners"])
        with subprocess.Popen([tool, "-d", apk], stdout=subprocess.PIPE) as proc:
            calls = instructions(proc.stdout, owners)
            if proc.wait():
                raise ValueError("DEX disassembly failed")
        data = dict(owners=sorted(owners), calls=calls)
        with tempfile.NamedTemporaryFile(dir=cache, mode="w", delete=False) as f:
            json.dump(data, f)
        os.replace(f.name, path)
    sites = {name: data["calls"].get(name, {}) for name in sorted(symbols)}
    return dict(apk=digest, cache_hit=reuse, with_instructions=sum(bool(x) for x in sites.values()),
                without_instructions=sum(not x for x in sites.values()), sites=sites)


def export_csv(result, path):
    def cell(value):
        return "'" + value if value.startswith(("=", "+", "-", "@", "\t", "\r", "\n")) else value

    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["Reference", "Caller and descriptor", "Instruction", "Occurrences"])
        for name, callers in result["sites"].items():
            if not callers:
                writer.writerow([cell(name), "", "", 0])
            for site, count in sorted(callers.items()):
                caller, _, opcode = site.rpartition(" ")
                writer.writerow([cell(name), cell(caller), opcode, count])


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("apk", type=Path)
    parser.add_argument("scan", type=Path)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--dexdump", default="prebuilts/sdk/tools/linux/bin/dexdump")
    parser.add_argument("--csv", type=Path)
    args = parser.parse_args()
    result = trace(args.apk, json.loads(args.scan.read_text()), args.cache, args.dexdump)
    if args.csv:
        export_csv(result, args.csv)
    print(json.dumps(result, indent=2))
