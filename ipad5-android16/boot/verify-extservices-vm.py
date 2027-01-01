"""Check the ExtServices boot receiver in a retained H4 VM log."""
import argparse
import mmap
from pathlib import Path
import re
import runpy

ui = runpy.run_path(str(Path(__file__).with_name("check-h4-systemui.py")))
NAME = b"android.ext.services"
STEPS = (
    (4, b"AdServices files cleanup receiver received BOOT_COMPLETED broadcast for user 0"),
    (3, b"AdServices files cleanup receiver data deletion success: true"),
    (3, b"Scheduled AdServicesAppsearchDeleteJobService with job id: 27"),
    (3, b"Disabled AdServices files cleanup receiver"),
)


def check(server, events, manager, receiver):
    history = sorted(set(events))
    if len(history) != 2:
        raise ValueError("Expected one ExtServices process start and bind")
    start, pid, uid, reason, component = history[0]
    bound = history[1][0]
    if (start >= bound or (reason, component) != (b"on-hold", b"")
            or history[1][1:] != (pid, None, None, None) or not 10000 <= uid < 100000):
        raise ValueError("Unexpected ExtServices process history")
    starts = []
    for user, writer, seq, _, msg in set(manager):
        if (user, writer) != (1000, server) or NAME not in msg:
            continue
        match = re.match(rb"Start proc (\d+):android\.ext\.services/u0a(\d+) ", msg)
        if match:
            starts.append((seq, int(match[1]), int(match[2]) + 10000))
        if any(x in msg for x in (b"Killing ", b"has died", b"crashed service",
                                  b"Got obituary", b"ANR in", b"Force stopping")):
            raise ValueError(f"ExtServices restart or fault at sequence {seq}")
    if (len(starts) != 1 or starts[0][1:] != (pid, uid) or not start < starts[0][0] < bound):
        raise ValueError("Conflicting or missing ActivityManager start")
    steps = []
    last = bound
    for user, writer, seq, level, msg in sorted(set(receiver), key=lambda e: e[2]):
        if b"data deletion success: false" in msg:
            raise ValueError("Boot cleanup failed")
        if (level, msg) in STEPS:
            if (user, writer) != (uid, pid) or seq <= last:
                raise ValueError("Wrong ExtServices sender or sequence")
            steps.append((level, msg))
            last = seq
    if tuple(steps) != STEPS:
        raise ValueError("Missing, duplicate or out-of-order cleanup step")
    return pid, start, bound, last


def verify(mem):
    server = ui["service_record"](mem)[0]
    decoder = ui["decoder"]
    return check(server, decoder["process_events"](mem, server, NAME),
                 decoder["text_entries"](mem, b"ActivityManager"),
                 decoder["text_entries"](mem, b"extservices"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ram", type=Path)
    with parser.parse_args().ram.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as m:
        pid, start, bound, disabled = verify(m)
    print(f"PASS ExtServices pid={pid} start={start} bound={bound} cleanup and disable={disabled}")
    print("No restart found in retained events. Later liveness and notification delivery untested.")
