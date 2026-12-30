"""Inspect only Launcher3 timing records in a running disposable H4 guest."""
import mmap
from pathlib import Path
import re
import runpy
import struct
import sys
import time

logd = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
HEADER = logd["HEADER"]
TAGS = {30005: "request", 30014: "process", 30010: "bound", 30043: "resumed-focus",
        30007: "resume-request", 30057: "create", 30059: "start",
        30022: "resume", 30064: "top", 30009: "display", 60004: "draw"}
APP = b"com.android.launcher3"
LAUNCHER = (APP + b"/.uioverrides.QuickstepLauncher",
            APP + b".uioverrides.QuickstepLauncher")

TASKBAR = {
    b"onUserUnlocked displayId=": "unlock",
    b"onUserUnlocked: recreating all taskbars!": "recreate",
    b"recreateTaskbarForDisplay: getting device profile": "profile",
    b"recreateTaskbarForDisplay: destroying taskbar": "clear",
    b"recreateTaskbarForDisplay: creating taskbar": "build",
    b"recreateTaskbarForDisplay: updating taskbar device profile": "update",
    b"recreateTaskbarForDisplay: adding rootView": "attach",
    b"recreateTaskbarForDisplay: adding root layout": "attach-layout",
    b"onUserUnlocked: addTaskbarRootViewToWindow()": "add-view",
    b"setActivity: mActivity=": "activity",
}
QUICKSTEP = {b"onCreate: user=": "service", b"onUserUnlocked: userId=": "user"}
TASKBAR_TAGS = {b"TaskbarManager": TASKBAR, b"TouchInteractionService": QUICKSTEP,
                b"IDP": {b"After initGrid:": "grid-ready"}}
STEPS = ("user", "unlock", "recreate", "profile", "clear", "build", "attach", "attach-layout",
         "add-view", "activity")


def taskbar_events(mem):
    # Restrict the diagnostic to logd's debug messages from the launcher
    # main thread. Never include runtime object descriptions in the report.
    hits = {}
    for tag, allowed in TASKBAR_TAGS.items():
        key = b"\x03" + tag + b"\0"
        for m in re.finditer(re.escape(key), mem):
            pos = m.start() - HEADER.size
            if pos < 0:
                continue
            head = HEADER.unpack_from(mem, pos)
            uid, pid, tid, seq, sec, ns, size = head
            if not (10000 <= uid < 20000 and 0 < pid == tid < 4194304 and
                    0 < seq < 1 << 48 and ns < 10**9 and len(key) + 2 <= size <= 4068):
                continue
            data = mem[m.start():m.start()+size]
            if (len(data) != size or not data.startswith(key) or not data.endswith(b"\0")
                    or HEADER.unpack_from(mem, pos) != head):
                continue
            for prefix, label in allowed.items():
                if data[len(key):].startswith(prefix):
                    mark = (sec * 10**9 + ns, pid, label)
                    if hits.setdefault(seq, mark) != mark:
                        return []
                    break
    # Reject a wall clock adjustment that would reorder events.
    ordered = [hits[i] for i in sorted(hits)]
    if any(a[0] > b[0] for a, b in zip(ordered, ordered[1:])):
        return []
    return ordered


def taskbar_phases(marks):
    # A locked device may have probed the profile several times. Only
    # interpret one uninterrupted default-display creation after unlock.
    if len({pid for _, pid, _ in marks}) != 1:
        return
    starts = [i for i, (_, _, label) in enumerate(marks) if label == "user"]
    if len(starts) != 1:
        return
    # Some builds omit the optional grid timing. Keep the enclosing
    # device profile interval comparable when that is the case.
    span = [mark for mark in marks[starts[0]:] if mark[2] != "grid-ready"]
    if tuple(label for _, _, label in span) != STEPS:
        return
    times = {label: t for t, _, label in span}
    if (times["activity"] - times["user"] > 120 * 10**9
            or any(a[0] > b[0] for a, b in zip(span, span[1:]))):
        return
    return [(name, (times[end] - times[start]) / 1e6) for name, start, end in (
        ("to-profile", "user", "profile"), ("profile", "profile", "clear"),
        ("clear", "clear", "build"), ("construct", "build", "attach"),
        ("attach", "attach", "add-view"), ("to-activity", "add-view", "activity"))]


def taskbar_report(mem):
    marks = taskbar_events(mem)
    if not marks or len({pid for _, pid, _ in marks}) != 1:
        return []
    unlocks = [t for t, _, label in marks if label == "user"]
    if len(unlocks) != 1:
        return []
    report = [f"VM Quickstep {(t - unlocks[0]) / 1e6:.1f} ms {label}" for t, _, label in marks]
    phases = taskbar_phases(marks)
    if phases:
        report.extend(f"VM taskbar interval {name} {ms:.1f} ms" for name, ms in phases)
    else:
        report.append("VM taskbar intervals incomplete")
    return report


def decode(payload):
    if len(payload) < 6 or payload[4] != 3:
        return
    code, = struct.unpack_from("<I", payload)
    if code not in TAGS:
        return
    fields = []
    i = 6
    for _ in range(payload[5]):
        kind = payload[i]
        i += 1
        if kind in (0, 1):
            fields.append(struct.unpack_from("<i" if kind == 0 else "<q", payload, i)[0])
            i += 4 << kind
        elif kind == 2:
            size, = struct.unpack_from("<I", payload, i)
            i += 4
            fields.append(payload[i:i+size])
            i += size
        else:
            return
    if i != len(payload):
        return
    if code in (30014, 30010):
        if fields[3 if code == 30014 else 2] != APP:
            return
    elif code == 30009:
        if len(fields) != 4 or fields[0] != 0 or fields[2] != LAUNCHER[0]:
            return
    elif not any(f in LAUNCHER for f in fields):
        return
    duration = fields[-1] if code in (30009, 30057, 30059, 30022) else None
    if duration is not None and (type(duration) is not int or not 0 <= duration < 120000):
        return
    return TAGS[code], duration


def events(mem):
    found = {}
    for hit in re.finditer(re.escape(APP), mem):
        for offset in (11, 16, 21, 26):
            pos = hit.start() - offset
            if pos < HEADER.size or mem[pos+4] != 3:
                continue
            header = HEADER.unpack_from(mem, pos - HEADER.size)
            uid, pid, tid, seq, sec, ns, size = header
            if not (uid >= 1000 and 0 < pid < 4194304 and 0 < tid < 4194304 and
                    0 < seq < 1 << 48 and ns < 10**9 and 16 < size <= 4068):
                continue
            data = mem[pos:pos+size]
            if len(data) != size or HEADER.unpack_from(mem, pos - HEADER.size) != header:
                continue
            try:
                event = decode(data)
            except (IndexError, struct.error):
                continue
            if event and (event[0] not in ("process", "bound", "display", "request", "resumed-focus",
                                          "resume-request") or uid == 1000):
                found[seq] = (sec * 10**9 + ns, *event)
    return sorted(found.values())


def collect(mem, seconds=0):
    # Time samples from the same RAM mapping only. Early event chunks can
    # disappear before the activity is displayed. Keep no raw log fields.
    samples = set()
    deadline = time.monotonic() + seconds
    while True:
        current = events(mem)
        samples.update(current)
        if any(label == "display" for t, label, d in current) or time.monotonic() >= deadline:
            return sorted(samples)
        time.sleep(.5)


def phases(rows):
    # Durations derive from Android uptime, while logd stamps wall time.
    # Reject inconsistent samples rather than inventing missing intervals.
    def single(name):
        hits = [(t, duration) for t, label, duration in rows if label == name]
        return hits[0] if len(hits) == 1 else None

    request, create, display = map(single, ("request", "create", "display"))
    if not (request and create and display):
        return None
    before = (create[0] - request[0]) / 1e6 - create[1]
    after = (display[0] - create[0]) / 1e6
    elapsed = (display[0] - request[0]) / 1e6
    if min(before, after) < 0 or abs(elapsed - display[1]) > 250:
        return None
    return before, create[1], after


if __name__ == "__main__":
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] != "--collect"):
        raise SystemExit("Expected RAM_FILE [--collect]")
    path = Path(sys.argv[1])
    if (path.resolve() != path or path.parent.parent != Path("/dev/shm") or
            not path.parent.name.startswith("j72t-staged-") or path.name != "ram" or
            path.stat().st_size != 2 << 30):
        raise SystemExit("Expected H4 guest RAM file")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
        rows = collect(mem, 16 if "--collect" in sys.argv else 0)
    display = next(((t, d) for t, label, d in rows if label == "display"), None)
    if not display:
        raise SystemExit("No retained Launcher3 display timing")
    origin = display[0] - display[1] * 10**6
    for t, label, d in rows:
        if t <= display[0]:
            print(f"{(t-origin)/10**6:.1f} ms {label}" + ("" if d is None else f" duration {d} ms"))
    split = phases(rows)
    if split:
        print("Request to onCreate %.1f ms, callback %d ms, callback end to display %.1f ms" % split)
    else:
        print("No unambiguous activity breakdown")
