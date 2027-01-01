"""Match first mapper waits to their three Android clients in one private VM."""
import argparse
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
TAGS = (b"J72M5Time", b"J72Sphal", b"J72PvrBridge", b"J72AppPvrBridge")


def check(rows, mode):
    if mode not in ("control", "delay", "cold"):
        raise ValueError("Unknown run type")
    rows = sorted(set(rows), key=lambda row: row[2])
    if len(rows) != 6 or len({r[2] for r in rows}) != len(rows):
        raise ValueError("Incomplete, ambiguous or extra mapper records")
    control = mode == "control"
    waiting, results = {}, {}
    for uid, pid, _, level, tag, msg in rows:
        if tag == TAGS[0]:
            match = re.fullmatch(rb"first=1 limit_ms=(\d+) elapsed_us=(\d+) result=(\w+)", msg)
            if not match or level != 4 or pid in waiting:
                raise ValueError("Unexpected mapper timing record")
            limit, elapsed = int(match[1]), int(match[2])
            if (limit != (50 if control else 150)
                    or match[3] != (b"timeout" if control else b"resolved")
                    or elapsed < {"control": 50000, "delay": 75000, "cold": 1}[mode]):
                raise ValueError("Unexpected first lookup result")
            waiting[pid] = (uid, elapsed)
            continue
        if pid not in waiting or uid != waiting[pid][0] or tag in results:
            raise ValueError("Unmatched mapper result")
        if tag == b"J72Sphal":
            expected = ((6, b"FAIL mapper query") if control else
                        (4, b"PASS real AHB and declared mapper via SPHAL namespace"))
        elif tag == b"J72PvrBridge":
            expected = ((6, b"FAIL mapper bridge") if control else
                        (4, b"PASS ICD mapper lookup real AHB valid and wrong-pitch rejected"))
        elif tag == b"J72AppPvrBridge":
            expected = ((5, f"UNAVAILABLE app ICD mapper lookup stage=6 uid={uid}".encode()) if control else
                        (4, f"PASS app ICD mapper lookup valid and wrong-pitch rejected uid={uid}".encode()))
        else:
            raise ValueError("Unexpected client")
        if (not (10000 <= uid < 100000 if tag == TAGS[-1] else uid == 1000)
                or (level, msg) != expected):
            raise ValueError("Wrong client identity or probe outcome")
        results[tag] = waiting.pop(pid)[1]
    if waiting or set(results) != set(TAGS[1:]):
        raise ValueError("Missing mapper outcome")
    return results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("control", "delay", "cold"))
    parser.add_argument("ram", type=Path)
    args = parser.parse_args()
    path = args.ram.absolute()
    if (path.name != "ram" or path.parent.parent != Path("/dev/shm")
            or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", path.parent.name)
            or path.resolve(strict=True) != path or path.parent.stat().st_mode & 0o077):
        raise SystemExit("Expected a private staged VM memory file")
    records = runpy.run_path(str(HERE / "read-vm-logd.py"))["text_entries"]
    guest = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))["guest_memory"]
    with guest(path.parent) as mem:
        results = check(((uid, pid, seq, level, tag, msg) for tag in TAGS
                         for uid, pid, seq, level, msg in records(mem, tag)), args.mode)
    for tag, elapsed in results.items():
        print(tag.decode(), elapsed, "us")
    print("PASS three controlled timeouts" if args.mode == "control" else "PASS three mapper clients")
