"""Time a tap or vertical swipe against changes in the disposable VM's primary plane."""
from pathlib import Path
import argparse
import json
import mmap
import os
import re
import runpy
import socket
import stat
import time

here = Path(__file__).parent
vk = runpy.run_path(str(here / "read-vkms-preview.py"))
command = runpy.run_path(str(here / "capture-vm-frame.py"))["command"]


def screen(window, *, include_nav=False, with_time=False):
    # Avoid PNG compression and format conversion while timing. Ignore
    # clock and navigation areas. Sample the green channel every 4 pixels.
    header = vk["HEADER"]
    before = window[:header.size]
    seq, magic, w, h, fmt, fb, uptime = header.unpack(before)
    if not seq or seq & 1 or not fb or not uptime:
        return None
    if (magic, w, h) != (b"J72V", 384, 512) or fmt not in (b"AB24", b"XB24", b"XR24", b"AR24"):
        raise ValueError("Unexpected preview")
    data = window[header.size+32*1536+1:header.size+460*1536:16]
    if include_nav:
        nav = window[header.size+484*1536+1:header.size+512*1536:4]
    if before == window[:header.size]:
        sample = (seq, data, nav) if include_nav else (seq, data)
        return sample + (uptime,) if with_time else sample
    return None


def baseline(window):
    # A compositor update can overlap the first copy. Never inject a tap
    # until the sequence is even and unchanged across both sample regions.
    deadline = time.monotonic() + 0.25
    while True:
        sample = screen(window, include_nav=True)
        if sample is not None:
            return sample
        if time.monotonic() >= deadline:
            raise RuntimeError("No stable preview")
        time.sleep(0.002)


def dark_grid_count(changes):
    # The raw preview audit checks RGB. This separate, lower-cost check uses
    # only the existing green-channel samples for the direct Clock shortcut.
    low = bytes(int(i < 16) for i in range(256))
    count = 0
    for _, frame in changes:
        if len(frame) != 428 * 96:
            raise ValueError("Incomplete brightness grid")
        body = frame[8 * 96:]
        if body.translate(low).count(1) >= len(body) * .99:
            count += 1
    return count


def swipe_trace(changes, stamps, initial, matched):
    # Compare intervals, never absolute times from different clocks.
    if len(stamps) != len(changes):
        raise ValueError("Missing VKMS timestamps")
    target = next((data for t, data in changes if round(t * 1000, 1) == matched), None)
    rows = []
    for (t, data), (seq, ns) in zip(changes, stamps):
        previous = rows[-1] if rows else None
        rows.append(dict(host_ms=round(t * 1000, 1), guest_ns=ns, seq=seq,
                         skipped=((seq - initial) & 0xffffffff) // 2 - 1,
                         guest_gap_ms=round((ns - previous["guest_ns"]) / 1e6, 2) if previous else None,
                         host_gap_ms=round((t - changes[len(rows)-1][0]) * 1000, 2) if previous else None,
                         different_samples=sum(a != b for a, b in zip(data, target)) if target else None))
        initial = seq
    return rows


def measure(stream, window, x, y, hold, duration, swipe_to=None, *, match=None, origin=None):
    if not (0 <= x < 384 and 0 <= y < 512 and 20 <= hold <= 160 and 1 <= duration <= 15):
        raise ValueError("Invalid point, duration or hold time")
    if swipe_to is not None and (not 0 <= swipe_to < 512 or hold < 100 or swipe_to == y):
        raise ValueError("Use a different end row and hold >=100 ms for swipes")
    seq, original, nav = baseline(window)
    nav_changes = []
    initial, stamps = seq, []
    move = [dict(type="abs", data=dict(axis=a, value=round(v * 32767 / n)))
            for a, v, n in (("x", x, 383), ("y", y, 511))]
    down, up = [dict(type="btn", data=dict(button="left", down=state)) for state in (True, False)]
    changes = []
    step = 0
    held = True
    start = time.monotonic()
    try:
        command(stream, "input-send-event", events=move + [down])
        while (now := time.monotonic()-start) < duration:
            if held and swipe_to is not None:
                target = min(8, int(now * 9000 / hold))
                if target > step:
                    step = target
                    row = y + (swipe_to - y) * step / 8
                    axis = dict(type="abs", data=dict(axis="y", value=round(row * 32767 / 511)))
                    command(stream, "input-send-event", events=[axis])
            if held and now * 1000 >= hold:
                command(stream, "input-send-event", events=[up])
                held = False
                release = time.monotonic()-start
            if int.from_bytes(window[:4], "little") != seq:
                current = screen(window, include_nav=True, with_time=True)
                if current and current[0] != seq:
                    seq, data, strip, ns = current
                    stamps.append((seq, ns))
                    elapsed = time.monotonic() - start
                    changes.append((elapsed, data))
                    nav_changes.append((elapsed, strip))
            time.sleep(0.001)
    finally:
        if held:
            command(stream, "input-send-event", events=[up])
    if held:
        raise RuntimeError("Input release missed the deadline")
    report = summarize(x, y, release, duration, original, changes, swipe_to)
    report["first_commit_ms"] = round(changes[0][0] * 1000, 1) if changes else None
    report["nav_ms"] = summarize(x, y, release, duration, nav, nav_changes, swipe_to)["first_ms"]
    if match is not None:
        report["match_ms"] = next((round(t * 1000, 1) for t, frame in changes if match(frame)), None)
        # Record after input sampling so the comparison cannot block input.
        # Each row is host elapsed ms, guest commit ns, sequence, body changed.
        if report["match_ms"] is not None:
            previous = original
            trace = []
            for (elapsed, data), (number, ns) in zip(changes, stamps, strict=True):
                trace.append([round(elapsed * 1000, 1), ns, number, data != previous])
                previous = data
                if trace[-1][0] == report["match_ms"]:
                    break
            report["body_commits"] = dict(baseline=initial, rows=trace)
    if swipe_to is not None:
        report["swipe_trace"] = swipe_trace(changes, stamps, initial, report.get("match_ms"))
    if os.getenv("J72T_VM_CLOCK_CANVAS") and (x, y, swipe_to) == (57, 44, None):
        report["clock_updates"] = len(changes)
        report["clock_dark_grids"] = dark_grid_count(changes)
    if origin is not None:
        report["input_since_boot_ms"] = round((start - origin) * 1000, 1)
    return report


def summarize(x, y, release, duration, original, changes, swipe_to):
    def difference(a, b):
        return sum(abs(l - r) >= 5 for l, r in zip(a, b))
    # Compare once the measurement is over so host analysis cannot delay release.
    first = major = last = None
    previous = original
    visible = 0
    for t, data in changes:
        ms = round(t * 1000, 1)
        pixels = difference(original, data)
        if first is None and pixels >= 32:
            first = ms
        if major is None and pixels >= 1024:
            major = ms
        if difference(previous, data) >= 32:
            visible += 1
            last = ms
        previous = data
    return dict(x=x, y=y, swipe_to=swipe_to, hold_ms=round(release*1000, 1), first_ms=first, major_ms=major,
                last_change_ms=last, changed_samples=difference(previous, original),
                frames=visible, duration_s=duration)


def run(path, *args, match=None, origin=None):
    work = path.resolve(strict=True)
    endpoint = work / "wake.sock"
    if (work.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[A-Za-z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not all((work / f).is_file() for f in ("preview-enabled", "touch-enabled", "input-enabled"))
            or endpoint.is_symlink() or not endpoint.is_socket() or endpoint.stat().st_uid != os.getuid()):
        raise ValueError("Expected a private touch-enabled VM")
    with os.fdopen(os.open(work / "ram", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f, \
         socket.socket(socket.AF_UNIX) as sock:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != 2 << 30 or st.st_uid != os.getuid():
            raise ValueError("Unexpected guest memory file")
        sock.settimeout(4)
        sock.connect(str(endpoint))
        with sock.makefile("rwb", buffering=0) as stream, \
             mmap.mmap(f.fileno(), vk["SIZE"], access=mmap.ACCESS_READ, offset=vk["OFFSET"]) as window:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Missing QMP greeting")
            command(stream, "qmp_capabilities")
            if not command(stream, "query-status")["running"] or not any(
                    m["current"] and m["absolute"] and m["name"] == "QEMU HID Tablet"
                    for m in command(stream, "query-mice")):
                raise RuntimeError("The expected guest input is unavailable")
            return measure(stream, window, *args, match=match, origin=origin)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("guest", type=Path)
    p.add_argument("x", type=int)
    p.add_argument("y", type=int)
    p.add_argument("--hold", type=int, default=60)
    p.add_argument("--duration", type=float, default=2.5)
    p.add_argument("--swipe-to", type=int, help="Vertical destination row, use --hold 150")
    a = p.parse_args()
    print(json.dumps(run(a.guest, a.x, a.y, a.hold, a.duration, a.swipe_to)))
