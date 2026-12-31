"""Verify wakeup sources in the private ARM64 VM while the kernel ring is retained."""
import json
from pathlib import Path
import re
import runpy
import sys
import time

here = Path(__file__).resolve().parent
paths = runpy.run_path(str(here / "h4-wakeup-policy.py"))["NODES"]
reader = runpy.run_path(str(here / "audit-h4-volume.py"))
PREFIX = b"\xff\xff?J72VM wake "
NODE = re.compile(rb"node=(\d+) path=([a-zA-Z0-9_./:@,-]{1,255}) end")
READ = re.compile(rb"read=(\d+) pid=([1-9]\d{0,6}) end")
EXPECTED = dict(enumerate(("/devices/platform/gpio-keys/wakeup/wakeup0", *paths)))


def check(ram, entries):
    service = set()
    for uid, pid, seq, _, msg in entries:
        if uid != 1000 or not 1 < pid < 4194304 or not 0 < seq < 1 << 48:
            raise ValueError("Unexpected suspend-service identity")
        service.add(pid)
        if b"Error opening wakeup" in msg or b"Permission denied" in msg:
            raise ValueError("Suspend-service access failure")
    if len(service) != 1:
        raise ValueError("Cannot identify a unique suspend service")
    pid = service.pop()
    found, reads = {}, set()
    pos = 0
    while (pos := ram.find(PREFIX, pos)) != -1:
        pos += len(PREFIX)
        node, read = NODE.match(ram, pos), READ.match(ram, pos)
        if node:
            key = int(node[1])
            if key in EXPECTED:
                if key in found or node[2].decode() != EXPECTED[key]:
                    raise ValueError("Unexpected wakeup device path")
                found[key] = node[2].decode()
        elif read:
            if int(read[2]) == pid:
                reads.add(int(read[1]))
        else:
            raise ValueError("Incomplete kernel marker")
    if found != EXPECTED or not set(found) <= reads:
        raise ValueError("Missing suspend-service read or device registration")
    return dict(suspend_pid=pid, device_paths=found, confirmed_name_reads=sorted(set(found) & reads))


SLEEP = b"\xff\xff?PM: J72VM sleep "
RESULT = re.compile(rb"active=(\d+) sleep=(\d+) irq=(\d+) result=(-?\d+) end")
TIME = re.compile(rb"time pid=(\d+) end")
REASON = re.compile(rb"reason pid=(\d+) irq=(\d+) end")
CLOCKS = re.compile(rb"\xff\xff\?J72VM DWI clocks elapsed=(\d+) active=(\d+) end")


def sleep_stats(ram, pid):
    pos = 0
    values, times, reasons = [], [], []
    while (pos := ram.find(SLEEP, pos)) != -1:
        pos += len(SLEEP)
        for pattern, group in ((RESULT, values), (TIME, times), (REASON, reasons)):
            row = pattern.match(ram, pos)
            if row:
                group.append(tuple(map(int, row.groups())))
                break
        else:
            raise ValueError("Incomplete suspend marker")
    if len(values) != 1:
        raise ValueError("Missing or conflicting kernel suspend statistics")
    active, asleep, irq, error = values[0]
    if error or not irq or not active or asleep < 10**9:
        raise ValueError("Failed suspend or missing wake IRQ")
    if times != [(pid,)] or reasons != [(pid, irq)]:
        raise ValueError("Missing Android suspend time or reason read")
    at = ram.find(SLEEP)
    clock = CLOCKS.findall(ram[max(0, at - 131072):at + 131072])
    if len(clock) != 1:
        raise ValueError("Missing independent backlight clocks")
    elapsed, awake = map(int, clock[0])
    if abs(elapsed - awake - asleep / 1e6) > 5 or active / 1e6 > awake + 5:
        raise ValueError("Kernel suspend statistics disagree with backlight clocks")
    return dict(overhead_ns=active, suspended_ns=asleep, wake_irq=irq,
                backlight_sleep_ms=elapsed - awake)


def follow(ram, log, guest, stats):
    # Hold a single read-only mapping. Save only early structured markers.
    # The service's PID is identified later at display suspend/resume.
    evidence = bytearray()
    pos = 0
    while (pos := ram.find(PREFIX, pos)) != -1:
        pos += len(PREFIX)
        row = NODE.match(ram, pos) or READ.match(ram, pos)
        if not row or len(evidence) > 16384:
            raise ValueError("Invalid early wakeup trace")
        evidence.extend(PREFIX + row[0] + b"\0")
    for _ in range(235):
        content = log.read_text()
        if "Private guest: " + str(guest) + "\n" not in content:
            raise ValueError("Guest and log differ")
        if "VM Camera2 launcher restored" in content:
            entries = list(reader["entries"](ram, b"android.system.suspend-service"))
            report = check(evidence, entries)
            if stats:
                report.update(sleep_stats(ram, report["suspend_pid"]))
                if any(b"suspend time" in msg or b"wakeup reasons" in msg
                       for _, _, _, level, msg in entries if level >= 6):
                    raise ValueError("Android rejected the suspend data")
            return report
        if "VM exit scan finished" in content:
            break
        time.sleep(1)
    raise ValueError("Missing post-wake confirmation")


if __name__ == "__main__":
    stats = sys.argv[1:2] == ["--sleep"]
    if len(sys.argv) != 3 + int(stats):
        sys.exit("Expected [--sleep] PRIVATE_H4_GUEST_DIR GUEST_LOG")
    root, log = map(Path, sys.argv[-2:])
    print(json.dumps(reader["inspect"](root, lambda ram: follow(ram, log, root, stats)), indent=2))
