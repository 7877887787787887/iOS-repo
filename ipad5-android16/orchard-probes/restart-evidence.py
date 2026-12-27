#!/usr/bin/env python3
"""Summarize J72t restart evidence without copying journal messages or identifiers."""
import datetime as dt
import json
from pathlib import Path
import re
import subprocess
import sys

PATTERNS = {
    "kernel panic": r"kernel panic - not syncing",
    "kernel fault": r"\bOops:|Unable to handle kernel|Internal error:|BUG:|Call trace:",
    "watchdog stall": r"watchdog.*(?:lockup|timeout expired|did not stop)|rcu: .*detected stalls",
    "memory pressure": r"Out of memory:|oom-kill:|Killed process \d+",
    "graphics fault": r"(?:adbe|powervr|pvr|drm).*?(?:fault|timed out|hang|reset failed)",
    "storage fault": r"(?:nvme|ext4|pcie).*?(?:I/O error|timed out|controller is down|fatal)",
    "battery warning": r"critical battery|battery.*critically low|battery.*shutdown",
    "suspend entry": r"PM: suspend entry|Entering sleep state",
    "Omarchy requested suspend": r"suspend requested from client .*unit omarchy-powerd\.service",
    "suspend exit": r"PM: suspend exit",
    "shutdown requested": r"systemd-shutdown|Reached target (?:System Reboot|System Power Off)|Shutting down\.|reboot: Restarting system",
    "allocator process exited": r"allocator-service.*(?:aborted|dumped core|signal 6)",
}


def classify(message):
    return [label for label, pattern in PATTERNS.items() if re.search(pattern, message, re.I)]


def inspect(records):
    events = {}
    latest = None
    for line in records:
        record = json.loads(line)
        timestamp = dt.datetime.fromtimestamp(int(record["__REALTIME_TIMESTAMP"]) / 1e6, dt.timezone.utc)
        latest = timestamp if latest is None else max(latest, timestamp)
        message = record.get("MESSAGE")
        if not isinstance(message, str):
            continue
        for label in classify(message):
            events[label] = timestamp
    return latest, events


def main():
    if Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2] != [b"apple,j72t", b"apple,s8003"]:
        sys.exit("Not a running J72t Linux session")
    # The same time window is used after later reboots. Never assume -1 is the incident.
    args = ["journalctl", "--no-pager", "--output=json", "--output-fields=MESSAGE",
            "--since=2026-12-27 01:51:30 UTC", "--until=2026-12-27 01:52:57 UTC"]
    data = subprocess.run(args, stdout=subprocess.PIPE, check=True, timeout=12).stdout
    # An unscoped time query can omit the final kernel record of an old boot.
    # Re-query just the boots found in the window, retaining the original bounds.
    rows = data.splitlines()
    boots = {json.loads(line).get("_BOOT_ID") for line in rows}
    for boot in boots:
        if isinstance(boot, str) and re.fullmatch("[0-9a-f]{32}", boot):
            rows.extend(subprocess.run(args + ["--boot=" + boot], stdout=subprocess.PIPE,
                                       check=True, timeout=12).stdout.splitlines())
    latest, events = inspect(rows)
    print("Last retained incident record (UTC)", latest or "unavailable")
    for name, timestamp in sorted(events.items(), key=lambda pair: pair[1]):
        print(timestamp.isoformat(), name)
    pstore = Path("/sys/fs/pstore")
    if pstore.is_dir():
        print("Current persistent crash records", sum(p.is_file() for p in pstore.iterdir()))
    print("Missing records cannot rule out a crash or power interruption.")


if __name__ == "__main__":
    main()
