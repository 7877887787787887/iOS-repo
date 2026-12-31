"""Verify early error reporting in the private H4 guest with no cpufreq."""
from pathlib import Path
import json
import re
import runpy
import sys

reader = runpy.run_path(str(Path(__file__).resolve().with_name("audit-h4-volume.py")))
TAGS = (b"CpuMonitorService", b"ActivityManager", b"SystemServerTiming",
        b"SystemServiceRegistry", b"DropBoxManagerService")


def check(server, rows):
    def events(tag):
        return {(seq, level, msg) for uid, pid, seq, level, msg in rows[tag]
                if uid == 1000 and pid == server}

    if not 1 < server < 4194304:
        raise ValueError("Invalid Android server")
    cpu = {seq for seq, level, msg in events(TAGS[0])
           if level >= 6 and msg.startswith(b"Failed to initialize CPU info reader.")}
    pending = {seq for seq, level, msg in events(TAGS[1])
               if level == 5 and msg == b"J72VM DropBox pending publication"}
    starts = {seq for seq, _, msg in events(TAGS[2]) if msg == b"StartDropBoxManager"}
    ends = {seq for seq, _, msg in events(TAGS[2])
            if re.fullmatch(rb"StartDropBoxManager took to complete: [0-9]+ms", msg)}
    if any(b"dropbox" in msg.lower() for _, level, msg in events(TAGS[3]) if level >= 5):
        raise ValueError("Unexpected registry error for DropBox")
    submissions = {seq for seq, level, msg in events(TAGS[4])
                   if level == 4 and msg.startswith(b"add tag=") and b" isTagEnabled=true " in msg}
    if len(cpu) != 1 or len(starts) != 1 or len(ends) != 1 or not pending or not submissions:
        raise ValueError("Incomplete startup evidence")
    if not min(cpu) < min(pending) <= max(pending) < min(starts) < min(ends) < max(submissions):
        raise ValueError("Unexpected error reporting sequence")
    return dict(server=server, cpu_warning=min(cpu), early_skips=len(pending),
                service_start=min(starts), service_ready=min(ends),
                later_submissions=sum(seq > min(ends) for seq in submissions))


def audit(ram):
    return check(reader["service"](ram)[0], {tag: list(reader["entries"](ram, tag)) for tag in TAGS})


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Expected PRIVATE_H4_GUEST_DIR")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), indent=2))
