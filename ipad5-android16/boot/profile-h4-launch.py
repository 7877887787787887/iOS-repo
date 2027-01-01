"""Inspect only Launcher3 timing records in a running disposable H4 guest."""
import mmap
from pathlib import Path
import re
import runpy
import struct
import sys
import time
from typing import NamedTuple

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


class Sample(NamedTuple):
    time_ns: int
    index: int
    uptime_cs: int
    start: int
    state: str
    ticks: int
    nice: int
    core: int
    cpu_ns: int
    wait_ns: int


def scheduler_samples(mem, launcher):
    """Match only structured Android shell records for this launcher's main thread."""
    key = b"\x04J72LaunchCPU\0"
    rows = {}
    for hit in re.finditer(re.escape(key), mem):
        pos = hit.start() - HEADER.size
        if pos < 0:
            continue
        header = HEADER.unpack_from(mem, pos)
        uid, pid, tid, seq, sec, ns, size = header
        if not (uid == 2000 and 0 < pid == tid < 4194304 and 0 < seq < 1 << 48
                and ns < 10**9 and len(key) < size <= 160):
            continue
        data = mem[hit.start():hit.start()+size]
        if len(data) != size or HEADER.unpack_from(mem, pos) != header or not data.startswith(key):
            continue
        match = re.fullmatch(rb"(\d{1,2}) (\d+) (\d+\.\d\d) (\d+) ([RSD]) (\d+) (\d+) (-?\d+) "
                             rb"([01]) (\d+|-) (\d+|-)\n?\0", data[len(key):])
        if not match or int(match[2]) != launcher:
            continue
        sample = Sample(sec * 10**9 + ns, int(match[1]), int(match[3].replace(b".", b"")),
                        int(match[4]), match[5].decode(), int(match[6]) + int(match[7]),
                        int(match[8]), int(match[9]), *(-1 if v == b"-" else int(v)
                                                      for v in (match[10], match[11])))
        if (sample.index >= 75 or not -20 <= sample.nice <= 19
                or not 0 < sample.start <= sample.uptime_cs + 1
                or (sample.cpu_ns < 0) != (sample.wait_ns < 0)
                or rows.setdefault(seq, sample) != sample):
            return []
    ordered = [rows[i] for i in sorted(rows)]
    for a, b in zip(ordered, ordered[1:]):
        elapsed = b.time_ns - a.time_ns
        if (a.start != b.start or b.index <= a.index or b.uptime_cs <= a.uptime_cs or elapsed <= 0
                or abs(elapsed - (b.uptime_cs-a.uptime_cs) * 10**7) > 100_000_000
                or (a.cpu_ns < 0) != (b.cpu_ns < 0) or b.cpu_ns < a.cpu_ns or b.wait_ns < a.wait_ns
                or b.ticks < a.ticks):
            return []
    return ordered


# Guest-side atrace records use boot time. logd uses wall time. Align them
# only when the paired CPU samples agree, allowing for shell scheduling and
# /proc/uptime rounding. A wake label describes context, not causality.
WAKE = rb"(?:binder|render|loader|server|compositor|art|prefs|fonts|same|other|reply)"
WORK = rb"(?:main|render) (?:egl|shader|bitmap|draw|inflate|taskbar|frame|resources|init|gpu|sync|present|compile|binder)"
STAMP = rb"(\d{1,4}\.\d{6}) "


def wake_events(records, pid):
    rows = {}
    source = None
    for uid, writer, seq, level, line in records:
        # Android log can emit an empty record at the end of the pipe.
        if uid != 2000 or level != 4 or line in (b"", b"\n"):
            continue
        fields = line.removesuffix(b"\n").split(b" ", 2)
        if len(fields) != 3 or fields[1] != str(pid).encode():
            return []
        if source is None:
            source = writer
        if source != writer or rows.setdefault(seq, fields) != fields or len(rows) > 512:
            return []
    if not rows:
        return []
    events = []
    ordered = [rows[i] for i in sorted(rows)]
    end, _, counts = ordered.pop()
    if end != b"end" or not re.fullmatch(rb"[1-9]\d{0,6} \d{1,3} 0 1", counts):
        return []
    if int(counts.split()[1]) != len(ordered):
        return []
    for kind, _, data in ordered:
        if kind not in (b"wait", b"span"):
            return []
        match = re.fullmatch(STAMP + STAMP + (WAKE if kind == b"wait" else WORK), data)
        if not match:
            return []
        a, b = (int(x.replace(b".", b"")) * 1000 for x in match.groups())
        if not 49_999_000 <= b-a <= 12_000_000_000:
            return []
        label = data.split(b" ", 2)[2].decode("ascii")
        events.append((a, b, "wake " + label if kind == b"wait" else label))
    return sorted(events)


def trace_clock(marks, samples):
    users = [(t, pid) for t, pid, label in marks if label == "user"]
    if len(users) != 1 or len({pid for _, pid, _ in marks}) != 1 or len(samples) < 2:
        return None
    origin, pid = users[0]
    offsets = [s.time_ns - s.uptime_cs * 10**7 for s in samples]
    if max(offsets) - min(offsets) > 100_000_000:
        return None
    return pid, origin - sorted(offsets)[len(offsets)//2]


CPU_GROUPS = ("launcher", "server", "compositor", "systemui", "bootanim", "compiler",
              "zygote", "media", "graphics", "settings", "kernel", "tools", "network",
              "providers", "packages", "other")


def load_intervals(records, pid):
    """Validate successive process-counter differences without joining across gaps."""
    rows = {}
    source = None
    for uid, writer, seq, level, line in records:
        if uid != 2000 or level != 4 or line in (b"", b"\n"):
            continue
        if source is None:
            source = writer
        if (writer != source or not re.fullmatch(
                rb"\d{1,7} \d{1,2} \d{1,4}\.\d\d \d{1,4}\.\d\d \d{1,4}(?: \d{1,4}){23}\n?", line)):
            return []
        app, index, start, end, count, scan, *ticks = (int(f.replace(b".", b"")) for f in line.split())
        ticks, workers = ticks[:16], ticks[16:]
        # Several threads can inherit a RenderThread name. Bound work by
        # the last read in this scan and the first in the preceding one.
        span = end + scan - start
        for limit, (n, ran, queued) in ((8, workers[:3]), (2, workers[3:])):
            if n > limit or (n == 0 and (ran or queued)) or ran + queued > n * (10*span + 100):
                return []
        # The counters use 100 Hz ticks. Reads of different processes are not
        # simultaneous, so give rounding and scan overhead a small allowance.
        if (app != pid or not 1 <= index <= 31 or count < 1 or not 30 <= end-start <= 300
                or scan > 60 or sum(ticks) > 2*span + 20
                or rows.setdefault(seq, (index, start, end, ticks, workers, scan))
                != (index, start, end, ticks, workers, scan)):
            return []
    ordered = [rows[key] for key in sorted(rows)]
    for a, b in zip(ordered, ordered[1:]):
        if b[0] <= a[0] or b[1] < a[2] or ((b[0] == a[0]+1) != (b[1] == a[2])):
            return []
    return ordered


def load_report(mem, marks, samples):
    clock = trace_clock(marks, samples)
    if clock is None:
        return []
    pid, base = clock
    rows = load_intervals(logd["text_entries"](mem, b"J72Load"), pid)
    if not rows or rows[0][1] < samples[0].start - 1:
        return []
    result = []
    for index, start, end, ticks, workers, scan in rows:
        a, b = start * 10 - base/1e6, end * 10 - base/1e6
        if not -15000 <= a < b <= 30000:
            return []
        fields = " ".join(f"{name}={cpu*10}" for name, cpu in zip(CPU_GROUPS, ticks) if cpu)
        result.append(f"VM process CPU {index} {a:.1f} to {b:.1f} ms CPU-ms {fields}".rstrip())
        if scan:
            result.append(f"VM process scan {index} duration {scan*10} ms")
        for name, (n, ran, queued) in (("render", workers[:3]), ("numbered", workers[3:])):
            if n:
                result.append(f"VM Launcher workers {index} {name} n={n} ran {ran} ms queued {queued} ms")
    return result


def wake_report(mem, marks, samples):
    clock = trace_clock(marks, samples)
    if clock is None:
        return []
    pid, base = clock
    events = wake_events(logd["text_entries"](mem, b"J72WakeCPU"), pid)
    if any(a < samples[0].start * 10**7 - 10**7 or b > samples[-1].uptime_cs * 10**7 + 10**8
           for a, b, _ in events):
        return []
    return [f"VM Launcher trace {(a-base)/1e6:.1f} to {(b-base)/1e6:.1f} ms "
            f"duration {(b-a)/1e6:.1f} ms {label}" for a, b, label in events]


def driver_events(records, pid, *, surfaceflinger=False):
    """Retained slow calls from one launcher or SurfaceFlinger process."""
    rows = {}
    owner = None
    for uid, proc, seq, level, line in records:
        valid_uid = uid == 1000 if surfaceflinger else 10000 <= uid < 20000
        if proc != pid or level != 4 or not valid_uid:
            continue
        if owner is None:
            owner = uid
        m = re.fullmatch(rb"(opt|jit|execute|sync|pipeline|draw|idle|release|fence)"
                         rb" (\d{1,12}) (\d{1,12}) (\d{1,12})\n?", line)
        if owner != uid or not m:
            return []
        a, b, cpu = map(int, m.groups()[1:])
        event = (a, b, cpu, m[1].decode("ascii"))
        # Two independent clock reads can straddle a scheduling boundary.
        if (not 8000 <= b-a <= 120_000_000 or cpu > b-a+1000 or
                rows.setdefault(seq, event) != event or len(rows) > 8192):
            return []
    return sorted(rows.values())


def overlap_us(spans, start, end):
    """Wall time covered by at least one call. Nested intervals count once."""
    cursor = start
    total = 0
    for a, b in sorted(spans):
        total += max(0, min(b, end) - max(cursor, a))
        cursor = max(cursor, b)
    return total


def driver_report(mem, marks, samples):
    clock = trace_clock(marks, samples)
    if clock is None:
        return []
    pid, base_ns = clock
    base = base_ns // 1000
    events = driver_events(logd["text_entries"](mem, b"J72GpuTime"), pid)
    if not events or events[0][0] < (samples[0].start - 1) * 10000:
        return []
    result = []
    for a, b, cpu, label in events:
        result.append(f"VM GPU {label} {(a-base)/1000:.3f} to {(b-base)/1000:.3f} ms "
                      f"wall {(b-a)/1000:.3f} ms thread CPU {cpu/1000:.3f} ms")
    release = [(a, b) for a, b, _, name in events if name == "release"]
    if release:
        a, b = max(release, key=lambda span: span[1]-span[0])
        spans = [(x, y) for x, y, _, name in events if name in ("opt", "jit")]
        result.append(f"VM GPU longest retained release {(b-a)/1000:.3f} ms "
                      f"overlap with retained compiler calls {overlap_us(spans, a, b)/1000:.3f} ms")
    return result


def scheduler_report(mem, marks, *, samples=None):
    users = [(time_ns, pid) for time_ns, pid, label in marks if label == "user"]
    if len(users) != 1 or len({pid for _, pid, _ in marks}) != 1:
        return []
    origin, pid = users[0]
    if samples is None:
        samples = scheduler_samples(mem, pid)
    if len(samples) < 2:
        return []
    result = []
    for a, b in zip(samples, samples[1:]):
        if b.index != a.index + 1:
            continue
        run = (f"{(b.cpu_ns - a.cpu_ns)/1e6:.1f} ms" if b.cpu_ns > 0
               else f"{b.ticks - a.ticks} ticks")
        wait = f"{(b.wait_ns - a.wait_ns)/1e6:.1f} ms" if b.wait_ns > 0 else "unavailable"
        result.append(f"VM Launcher CPU {(a.time_ns-origin)/1e6:.1f} to {(b.time_ns-origin)/1e6:.1f} ms "
                      f"ran {run} queued {wait} state {b.state} nice {b.nice} cpu {b.core}")
    return result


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


def taskbar_report(mem, marks=None):
    if marks is None:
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
