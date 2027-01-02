"""Measure only a private two-vCPU H4 guest's host scheduling, from before cont."""
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time

ALL = {0, 1, 2, 3}


def workers(rows):
    pairs = [(row["cpu-index"], row["thread-id"]) for row in rows]
    if (len(pairs) != 2 or {i for i, _ in pairs} != {0, 1}
            or len({tid for _, tid in pairs}) != 2
            or any(type(i) is not int or type(tid) is not int or tid <= 1 for i, tid in pairs)):
        raise ValueError("Expected two distinct KVM workers")
    return [tid for _, tid in sorted(pairs)]


def topology(mode):
    if mode == "shared":
        return ALL, (ALL, ALL)
    if mode == "split":
        return {0, 1}, ({2}, {3})
    raise ValueError("Unknown layout")


def peer(sock, parent):
    pid, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    proc = Path("/proc") / str(pid)
    args = (proc/"cmdline").read_bytes().split(b"\0")
    if (uid != os.getuid() or os.getuid() == 0
            or (proc/"cwd").resolve() != Path.cwd()
            or (proc/"exe").resolve().name != "qemu-system-aarch64"
            or int((proc/"stat").read_text().rsplit(")", 1)[1].split()[1]) != parent
            or (Path("/proc")/str(parent)/"exe").resolve().name != "timeout"
            or b"-S" not in args or b"unix:placement.sock,server=on,wait=off" not in args):
        raise ValueError("Unexpected guest process")
    return proc


def command(stream, name):
    stream.write(json.dumps({"execute": name}).encode() + b"\n")
    for _ in range(16):
        response = json.loads(stream.readline(65536))
        if "event" not in response:
            if "return" not in response:
                raise ValueError(f"QMP failed for {name}")
            return response["return"]
    raise ValueError("Too many asynchronous QMP events")


def identify(proc, tids):
    for i, tid in enumerate(tids):
        if (proc/"task"/str(tid)/"comm").read_text().strip() != f"CPU {i}/KVM":
            raise ValueError("QMP thread does not match guest KVM worker")


def setup(sock, parent, mode):
    proc = peer(sock, parent)
    main, affinity = topology(mode)
    with sock.makefile("rwb", buffering=0) as stream:
        if "QMP" not in json.loads(stream.readline(65536)):
            raise ValueError("Expected QMP greeting")
        command(stream, "qmp_capabilities")
        if (command(stream, "query-status")["status"] != "prelaunch"
                or command(stream, "query-kvm")["enabled"] is not True):
            raise ValueError("Expected paused KVM cold launch")
        tids = workers(command(stream, "query-cpus-fast"))
        identify(proc, tids)
        for tid in [int(proc.name), *tids]:
            if os.sched_getaffinity(tid) != main:
                raise ValueError("Unexpected initial QEMU affinity")
        if mode == "split":
            for tid, cpus in zip(tids, affinity, strict=True):
                os.sched_setaffinity(tid, cpus)
        readers = [proc/"task"/str(tid)/"schedstat" for tid in tids]
        first = sample(proc, tids, mode, readers)
        command(stream, "cont")
        if not command(stream, "query-status")["running"]:
            raise ValueError("Guest did not start")
    return proc, tids, readers, first


def sample(proc, tids, mode, readers):
    main, affinity = topology(mode)
    t = time.monotonic_ns()
    if os.sched_getaffinity(int(proc.name)) != main:
        raise ValueError("Main loop affinity changed")
    values = []
    for tid, cpus, path in zip(tids, affinity, readers, strict=True):
        if os.sched_getaffinity(tid) != cpus:
            raise ValueError("KVM affinity changed")
        runtime, delay, timeslices = map(int, path.read_text().split())
        values.extend((runtime, delay, timeslices))
    return [t, *values, time.monotonic_ns()]


def record(mode, parent, origin, fine=False):
    path = Path.cwd()
    if (path.parent != Path("/dev/shm") or not path.name.startswith("j72t-staged-")
            or path.stat().st_uid != os.getuid() or path.stat().st_mode & 0o077
            or os.sched_getaffinity(0) != ALL
            or not 0 <= time.monotonic_ns()-origin < 4_000_000_000):
        raise ValueError("Expected a new private H4 run on a four-core host")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(2)
        while True:
            try:
                sock.connect("placement.sock")
                break
            except (FileNotFoundError, ConnectionRefusedError):
                if time.monotonic_ns()-origin > 3_000_000_000:
                    raise
                time.sleep(.005)
        proc, tids, readers, first = setup(sock, parent, mode)
    if mode == "split":
        os.sched_setaffinity(0, {0})
    rec = [first]
    with subprocess.Popen([sys.executable, "-B", "observer.py", str(origin)]) as observer:
        try:
            while observer.poll() is None:
                rec.append(sample(proc, tids, mode, readers))
                time.sleep(.004 if fine else .02)
            rec.append(sample(proc, tids, mode, readers))
            identify(proc, tids)
        except BaseException:
            observer.terminate()
            raise
        if observer.returncode:
            raise SystemExit(observer.returncode)
    with Path("placement.json").open("x") as fp:
        json.dump(dict(mode=mode, origin_ns=origin, tids=tids, pid=int(proc.name), fine=fine, samples=rec), fp)
    print("Verified KVM host scheduling samples", mode, len(rec))


def counters(trace, *, scope=None):
    """Check counter integrity and bound timing uncertainty from sampling."""
    topology(trace["mode"])
    origin = trace["origin_ns"]
    ids = [trace["pid"], *trace["tids"]]
    if (len(ids) != 3 or len(set(ids)) != 3 or any(type(n) is not int or n < 2 for n in ids)
            or type(origin) is not int or origin <= 0):
        raise ValueError("Invalid guest thread identities or clock")
    samples = trace["samples"]
    if not 2 <= len(samples) <= (65000 if trace.get("fine") is True else 15000):
        raise ValueError("Missing scheduling history")
    if scope is not None:
        start, stop = scope
        if not 0 < start < stop:
            raise ValueError("Invalid counter scope")
        # Cover both bracketing samples as well as the requested window.
        lo = origin + round(start * 1e9) - 85_000_000
        hi = origin + round(stop * 1e9) + 85_000_000
    previous = None
    for row in samples:
        if (len(row) != 8 or any(type(n) is not int or n < 0 for n in row)
                or not origin <= row[0] <= row[-1]
                or (row[-1]-row[0] > 10_000_000 and
                    (scope is None or not (row[-1] < lo or row[0] > hi)))):
            raise ValueError("Invalid scheduling sample")
        if previous is None:
            if row[-1] - origin >= 3_000_000_000:
                raise ValueError("Late monitoring start")
        elif (not previous[-1] < row[0] <= previous[0]+75_000_000
              or any(a > b for a,b in zip(previous[1:-1],row[1:-1]))):
            raise ValueError("Unordered counters or missing observation")
        previous = row
    return samples


def interval(trace, samples, start, stop):
    """Report both vCPUs separately. Their waits can overlap in real time."""
    origin = trace["origin_ns"]
    before, after = origin+round(start*1e9), origin+round(stop*1e9)
    a = next((r for r in reversed(samples) if r[-1] <= before), None)
    b = next((r for r in samples if r[0] >= after), None)
    if (not 0 <= start < stop or not a or not b
            or before-a[0] > 85_000_000 or b[-1]-after > 85_000_000):
        raise ValueError("Uncovered measurement window")
    def diff(i):
        return round((b[i]-a[i])/1e6, 3)
    return dict(duration_ms=round((stop-start)*1000, 3),
                extra_before_ms=round((before-a[0])/1e6, 3),
                extra_after_ms=round((b[-1]-after)/1e6, 3),
                run_ms=[diff(1), diff(4)], runnable_wait_ms=[diff(2), diff(5)],
                slices=[b[3]-a[3], b[6]-a[6]])


def windows(trace, boot, tour, rows):
    samples = counters(trace)
    if (tour.get("rapid") is not True or tour.get("short_trace")
            or not 0 < boot["boot_checked"] < boot["home"] < boot["duration"]):
        raise ValueError("Expected rapid launch and boot evidence")
    events = tour["events"]
    if [e[0] for e in events] != (["Apps","Settings"] + ["Scroll down","Scroll up"]*3
                                   + ["Home","Files","Home","Clock","Home"]):
        raise ValueError("Unexpected navigation sequence")
    presses = [boot["duration"] + pts[0][0] for _,pts,_ in events]
    if any(a >= b for a,b in zip(presses, presses[1:])):
        raise ValueError("Unordered gestures")
    result = {}
    for i in (1, 9, 11):
        label, points, _ = events[i]
        row = rows[label.lower()]
        stop = presses[i]+row["first_ms"]/1000
        if len(points) != 1 or row["black_frames"] or not presses[i] < stop < presses[i+1]:
            raise ValueError("Missing first app layout")
        result[label] = interval(trace, samples, presses[i], stop)
    result["scrolls"] = interval(trace, samples, presses[2], presses[8])
    result["navigation"] = interval(trace, samples, presses[0], presses[-1])
    return dict(mode=trace["mode"], samples=len(samples), windows=result)


def gap_windows(trace, boot, tour, swipes):
    """Join preview intervals on the host clock to verified guest gaps by sequence."""
    if trace.get("fine") is not True or tour.get("rapid") is not True or tour.get("short_trace"):
        raise ValueError("Expected a fine scheduling probe and rapid navigation")
    events = tour["events"]
    if [e[0] for e in events[2:9]] != ["Scroll down", "Scroll up"] * 3 + ["Home"]:
        raise ValueError("Unexpected swipe events")
    base = boot["duration"]
    presses = [base + pts[0][0] for _, pts, _ in events[2:9]]
    if any(a >= b for a, b in zip(presses, presses[1:])):
        raise ValueError("Out of order swipe times")
    samples = counters(trace, scope=(presses[0], presses[-1]))
    totals = interval(trace, samples, presses[0], presses[-1])
    times = {seq: base + t for t, seq in tour["frames"]}
    if len(times) != len(tour["frames"]):
        raise ValueError("Duplicate preview sequence")
    gaps = []
    keys = ("down", "up", "down2", "up2", "down3", "up3")
    for i, key in enumerate(keys):
        prev = -1
        for gap in swipes[key]["gaps"]:
            seq = gap["seq"]
            if (seq <= prev or seq-2 not in times or seq not in times
                    or not presses[i] <= times[seq-2] < times[seq] < presses[i+1]):
                raise ValueError("Gap without adjacent previews inside this swipe")
            prev = seq
            window = interval(trace, samples, times[seq-2], times[seq])
            if max(window["extra_before_ms"], window["extra_after_ms"]) > 10:
                raise ValueError("Imprecise host coverage around a gap")
            gaps.append(dict(swipe=key, guest=gap, host=window))
    return dict(mode=trace["mode"], scope="six swipes only", scrolls=totals, gaps=gaps)


def report(path, *, gaps=False):
    import zipfile
    with zipfile.ZipFile(path) as z:
        inputs = ("placement.json", "tour.json", "tour/tour.json", "tour-audit.log")
        if any(z.namelist().count(name) != 1 for name in inputs):
            raise ValueError("Expected one trace and one audited tour")
        trace, boot, tour, rows = (json.loads(z.read(name)) for name in inputs)
    if gaps:
        import runpy
        spacing = runpy.run_path(str(Path(__file__).with_name("replay-h4-spacing.py")))
        return gap_windows(trace, boot, tour, spacing["replay"](path)["swipes"])
    return windows(trace, boot, tour, rows)


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] in ("report", "gaps"):
        print(json.dumps(report(Path(sys.argv[2]), gaps=sys.argv[1] == "gaps"), indent=2))
    elif len(sys.argv) == 5 and sys.argv[1] == "--fine":
        record(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), fine=True)
    elif len(sys.argv) == 4:
        record(sys.argv[1], int(sys.argv[2]), int(sys.argv[3]))
    else:
        raise SystemExit("Expected [--fine] shared|split TIMEOUT_PID ORIGIN_NS or report|gaps LOG_ZIP")
