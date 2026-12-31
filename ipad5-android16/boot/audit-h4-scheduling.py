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


PREFIX = b"\xff\xff?J72VM sched "
MOVE = re.compile(rb"(cpu|cpuset|blkio) (foreground|background|root|top-app|restricted) "
                  rb"writer=([1-9]\d{0,6}) target=([1-9]\d{0,6}) from=0 to=([01])(?: exiting=([01]))? result=0 end")


def placements(server, ram):
    # Require a kernel-ring prefix, exclude the format string in rodata.
    changed, unconfirmed, exiting = {}, {}, {}
    pos = 0
    while (pos := ram.find(PREFIX, pos)) != -1:
        pos += len(PREFIX)
        row = MOVE.match(ram, pos)
        if not row or not 1 < int(row[3]) < 4194304 or not 1 < int(row[4]) < 4194304:
            raise ValueError("Failed or invalid kernel scheduling record")
        key = row[1].decode() + ":" + row[2].decode()
        if row[6] == b"1" and row[5] == b"1":
            raise ValueError("Exiting leader counted as moved")
        bucket = changed if row[5] == b"1" else exiting if row[6] == b"1" else unconfirmed
        if key in bucket or row[3] == row[4]:
            raise ValueError("Duplicate or self-directed placement")
        bucket[key] = (int(row[3]), int(row[4]))
    for group, controllers in (("top-app", ("cpu", "cpuset")),
                               ("background", ("cpu", "cpuset", "blkio"))):
        entries = [changed.get(c + ":" + group) for c in controllers]
        if not entries[0] or len(set(entries)) != 1 or entries[0][0] != server:
            raise ValueError("Missing coordinated system_server move to " + group)
    return dict(changed_groups=sorted(changed), unconfirmed_groups=sorted(unconfirmed),
                exiting_targets={key: dict(writer=pair[0], target=pair[1])
                                 for key, pair in sorted(exiting.items())})


def audit(ram, verify=False):
    server = reader["service"](ram)[0]
    rows = reader["entries"](ram, b"libprocessgroup")
    report = summarize(server, ((pid, seq, level, msg) for _, pid, seq, level, msg in rows))
    if verify:
        report.update(placements(server, ram))
    return report


if __name__ == "__main__":
    verify = sys.argv[1:2] == ["--placements"]
    if len(sys.argv) != 2 + int(verify):
        sys.exit("Usage: audit-h4-scheduling.py [--placements] PRIVATE_H4_GUEST_DIR")
    result = reader["inspect"](Path(sys.argv[-1]), lambda ram: audit(ram, verify))
    print(json.dumps(result, indent=2, sort_keys=True))
    if verify and any(result[key] for key in ("denied_writes", "generic_failure_messages",
                                               "other_or_incomplete_errors", "unconfirmed_groups")):
        sys.exit("Process-group errors or unconfirmed membership")
