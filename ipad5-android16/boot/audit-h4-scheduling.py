"""Summarize retained Android process-group errors in the disposable H4 VM."""
from collections import Counter
import json
from pathlib import Path
import re
import runpy
import sys

reader = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
DENIED = re.compile(rb"AddTidToCgroup failed to write '([1-9][0-9]{0,6})'; path=([a-z0-9_/-]*); (process|task): Permission denied")


def summarize(server, rows):
    seen = {}
    paths, writers = Counter(), Counter()
    targets = set()
    summaries = other = 0
    for pid, seq, level, msg in rows:
        if level < 6:
            continue
        if not (0 < seq < 1 << 48 and 0 < pid < 4194304):
            raise ValueError("Malformed process-group record")
        record = pid, level, msg
        if seq in seen:
            if seen[seq] != record:
                raise ValueError("Conflicting process-group records")
            continue
        seen[seq] = record
        match = DENIED.fullmatch(msg)
        if match and int(match[1]) < 4194304:
            targets.add(int(match[1]))
            paths[match[3].decode() + ":" + (match[2].decode() or "/")] += 1
            writers["system_server" if pid == server else "other"] += 1
        elif msg == b"Failed to add task into cgroup":
            # One syscall failure can also generate this second record.
            summaries += 1
        else:
            other += 1
    return dict(denied_writes=sum(paths.values()), targets=len(targets),
                denied_by_path=dict(paths), denied_by_writer=dict(writers),
                generic_failure_messages=summaries, other_or_incomplete_errors=other)


def audit(ram):
    server = reader["service"](ram)[0]
    rows = reader["entries"](ram, b"libprocessgroup")
    return summarize(server, ((pid, seq, level, msg) for _, pid, seq, level, msg in rows))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: audit-h4-scheduling.py PRIVATE_H4_GUEST_DIR")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), indent=2, sort_keys=True))
