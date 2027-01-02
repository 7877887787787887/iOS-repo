"""Capture the styled H4 gesture tour from the private VKMS preview."""
import hashlib
import json
import mmap
import os
from pathlib import Path
import runpy
import stat
import struct
import time

here = Path(__file__).parent
vk = runpy.run_path(str(here / "read-vkms-preview.py"))
command = runpy.run_path(str(here / "capture-vm-frame.py"))["command"]

# Label, x, start y, end y, seconds in contact, seconds to next input.
TOUR = [
    ("Apps", 184, 392, 115, .16, 2.9),
    ("Settings", 118, 168, 168, .07, 4.4),
    ("Scroll down", 182, 397, 138, .52, 3.8),
    ("Scroll up", 182, 130, 410, .49, 3.8),
    ("Home", 302, 498, 498, .07, 3.5),
    ("Files", 221, 391, 391, .07, 4.5),
    ("Home", 302, 498, 498, .07, 3.4),
    ("Clock", 57, 44, 44, .07, 4.6),
    ("Home", 302, 498, 498, .07, 4.0),
]
TIP_TAP = ("Done", 261, 448, 448, .07, 2.5)
RETRY_APPS = ("Retry apps", *TOUR[0][1:])


# Separate from the cold route so a fast reopen can never replace first-launch timing.
REOPEN = [
    ("Reopen Files", 221, 391, 391, .04, 1.8),
    ("Home", 302, 498, 498, .04, 1.0),
    ("Reopen Clock", 57, 44, 44, .04, 1.8),
    ("Home", 302, 498, 498, .04, 1.2),
]


def scroll_route(pairs):
    if type(pairs) is not int or pairs not in (1, 3):
        raise ValueError("Expected one or three scroll pairs")
    return TOUR[:2] + TOUR[2:4] * pairs + TOUR[4:]


def taskbar_tip(rgb):
    # Exact Done button and margin from the Canvas first-run tutorial.
    if len(rgb) != 384 * 512 * 3:
        return False
    region = b"".join(rgb[(384*y+200)*3:(384*y+290)*3] for y in range(422, 465))
    return hashlib.sha256(region).hexdigest() == (
        "ab1d1d6bfe982ed3f37389f82312406442aef9e87d882ca3c49cc0bfda3a83a3")


def moves(y, end, hold):
    # Sample Settings swipes at 120 Hz. Keep the launcher gesture unchanged.
    return round(hold * 120) - 1 if end != y and hold >= .4 else 12


def quick_contacts(route):
    """Exercise short taps and consecutive scrolls. Keep app timing windows intact."""
    return [(name, x, y, end, .04 if y == end else hold,
             1.1 if name.startswith("Scroll ") else delay)
            for name, x, y, end, hold, delay in route]


def rapid_route(*, trace=False, settled=False, late_scan=False):
    """Keep the exact six swipes and cold app taps, with less time between them."""
    delays = {"Apps": 1.05, "Settings": 1.85, "Scroll down": .8, "Scroll up": .8,
              "Home": .95, "Files": 2.1, "Clock": 1.7}
    if trace:
        # Leave room for the post-motion FrameTimeline snapshot and at
        # least half a second idle before the next press.
        delays.update({"Scroll down": 1.9, "Scroll up": 1.9})
    route = [(*gesture[:-1], delays[gesture[0]]) for gesture in quick_contacts(scroll_route(3))]
    if late_scan and not settled:
        raise ValueError("Late timing scan requires a settled trace")
    if settled:
        if not trace:
            raise ValueError("A settled scan requires timing instrumentation")
        # The first scroll follows cold Settings. Its system bars may
        # redraw up to a second after the finger has stopped.
        idx = next(i for i, row in enumerate(route) if row[0] == "Scroll down")
        route[idx] = (*route[idx][:-1], 2.8 if late_scan else 2.5)
    return route


def capture(work, output, stream):
    # The caller has checked the private test endpoint and completed all 22 actions.
    _, _, fmt, _, rgb = vk["snapshot"](work)
    if not vk["launcher_sample"](fmt, rgb):
        raise ValueError("Expected the unlocked styled test launcher")
    output.mkdir(mode=0o700)
    with os.fdopen(os.open(work / "ram", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or st.st_size != 2 << 30 or st.st_uid != os.getuid():
            raise ValueError("Unexpected test VM")
        with mmap.mmap(f.fileno(), vk["SIZE"], access=mmap.ACCESS_READ, offset=vk["OFFSET"]) as window:
            record(window, stream, output)
        save_timing(output, lambda offset, size: os.pread(f.fileno(), size, offset))
    _, _, fmt, _, rgb = vk["snapshot"](work)
    if not vk["launcher_sample"](fmt, rgb):
        raise ValueError("Tour did not return Home")


def save_timing(output, read):
    """Read only the display histories, using either pread or the cold recorder's mapping."""
    if os.getenv("J72T_VM_PANEL_TIMING") != "1":
        return

    def history(name, offset, fmt, column, magic):
        layout = struct.Struct(fmt)
        size = 2048 * layout.size
        # A live guest may still be publishing a row. Require two matching copies.
        def sample():
            raw = read(vk["OFFSET"] + offset, size)
            if len(raw) != size:
                raise ValueError("Short VKMS timing window")
            return layout.iter_unpack(raw)
        rows = sorted(a for a, b in zip(sample(), sample()) if a == b and a[0])
        if not rows or any(row[column] != magic for row in rows):
            raise ValueError("Missing VKMS " + name + " history")
        with (output / (name + ".json")).open("x") as out:
            json.dump(rows, out)

    history("commits", 0xd0000, "<II5Q", 1, 0x31544b56)
    if os.getenv("J72T_VM_PREFETCH") == "1":
        history("switches", 0xf0000, "<4IQ", 3, 0x31574b56)


def save_capture(dest, data, pixels):
    # Finalize the index only once all raw frames are present.
    if len(data["frames"]) != len(pixels) or len(pixels) > 1600:
        raise ValueError("Unexpected frame count")
    for (_, seq), rgb in zip(data["frames"], pixels, strict=True):
        if len(rgb) != 384 * 512 * 3 or type(seq) is not int or seq <= 0 or seq % 2:
            raise ValueError("Invalid buffered preview")
        with (dest / f"{seq}.rgb").open("xb") as file:
            file.write(rgb)
    with (dest / "tour.json").open("x") as file:
        json.dump(data, file)


def poll_delay(remaining):
    # Do not sleep across the next 120 Hz input deadline.
    return max(0., min(remaining, .001))


def record(window, stream, dest, *, first_launch=False, stock_drawer=False, charger_until=None, reopen=False):
    # SD storage can pause for seconds. Keep the original 1600-frame cap
    # (900 MiB of RGB plus up to 48 MiB when packed). Save after the last input.
    frames, events, pixels, guest_times = [], [], [], []
    # Keep at most 256 packed previews in place of RGB (+48 MiB maximum).
    paced = not reopen and os.getenv("J72T_VM_TIMED_MOVES") == "1"
    pending = {}
    move_ack = []
    down_ack = []
    sample_timing = None
    sample_launch = None
    launch_timeline = {}
    if os.getenv("J72T_VM_LAUNCH_TIMING") == "1":
        if (not first_launch or not stock_drawer or os.getenv("J72T_VM_PANEL_TIMING") != "1"
                or os.getenv("J72T_VM_FRAME_TIMELINE") == "1"):
            raise ValueError("Launcher timing needs a separate stock drawer trial")
        sample_launch = runpy.run_path(str(here / "sample-h4-timeline.py"))["sampler"](concurrent=True)
    timeline = []
    trace = not reopen and os.getenv("J72T_VM_SHORT_TRACE") == "1"
    if trace and (os.getenv("J72T_VM_RAPID") == "1" or sample_launch
                  or os.getenv("J72T_VM_CANVAS_SNAPSHOT") == "1"):
        raise ValueError("Short trace requires a separate uninstrumented rapid run")
    if trace or os.getenv("J72T_VM_FRAME_TIMELINE") == "1":
        if not first_launch or os.getenv("J72T_VM_PANEL_TIMING") != "1":
            raise ValueError("FrameTimeline requires a timed cold boot")
        sample_timing = runpy.run_path(str(here / "sample-h4-timeline.py"))["sampler"]()
    start = time.monotonic()

    def send(items):
        command(stream, "input-send-event", events=items)

    def button(down):
        return dict(type="btn", data=dict(button="left", down=down))

    def axis(a, value, maximum):
        return dict(type="abs", data=dict(axis=a, value=round(value * 32767 / maximum)))

    def until(target, *, contact=False):
        while time.monotonic() < target:
            if contact and target - time.monotonic() < .0005:
                # Avoid starting a copy just before the next move.
                wait = poll_delay(target - time.monotonic())
                if wait:
                    time.sleep(wait)
                continue
            seq = int.from_bytes(window[:4], "little")
            if seq and not seq & 1 and (not frames or frames[-1][1] != seq):
                t = time.monotonic()
                sample = vk["sample"](window, packed=True) if contact else vk["sample"](window)
                if sample:
                    seq = sample[0] * 2
                    if len(frames) >= 1600:
                        raise RuntimeError("Capture size limit")
                    if contact:
                        if len(pending) >= 256:
                            raise RuntimeError("Packed swipe buffer limit")
                        pending[len(pixels)] = sample[2]
                    pixels.append(sample[-1])
                    guest_times.append(round(sample[3] * 1e9))
                    frames.append((t - start, seq))
            # Restoring a task can issue two previews only 1.1 ms apart.
            # Poll the extra six-second capture more often. Preserve the
            # original cadence and missed-frame counts for the cold tour.
            wait = poll_delay(target - time.monotonic()) if contact else (.00035 if reopen else .003)
            if wait:
                time.sleep(wait)

    # The keyguard recorder already held the complete Home for 500 ms.
    # Send the first real input promptly instead of adding a filming pause.
    until(start + (.25 if first_launch and stock_drawer else 1.7))
    pairs = 3 if os.getenv("J72T_VM_REPEAT_SCROLL") == "1" else 1
    route = scroll_route(pairs)
    quick = os.getenv("J72T_VM_QUICK_CONTACTS") == "1"
    if quick:
        if (sample_timing and not trace) or not (first_launch and stock_drawer):
            raise ValueError("Quick contacts require the stock cold tour without FrameTimeline")
        route = quick_contacts(route)
    rapid = not reopen and os.getenv("J72T_VM_RAPID") == "1"
    if paced and not rapid:
        raise ValueError("Timed moves require the rapid six-swipe route")
    if rapid or trace:
        if not quick or pairs != 3 or sample_launch or charger_until is None:
            raise ValueError("Rapid navigation requires the timed six-swipe cold route")
        route = rapid_route(trace=trace, settled=trace, late_scan=trace)
    if reopen:
        if not quick or pairs != 3 or sample_launch or charger_until is not None:
            raise ValueError("Reopening requires the six-swipe quick tour and a separate capture")
        route = REOPEN.copy()
    while route:
        label, x, y, end, hold, duration = route.pop(0)
        if stock_drawer and label == "Settings":
            # The keyboard app is not present on every fresh boot.
            if not pixels:
                raise ValueError("No drawer preview")
            try:
                x = stock_settings_x(pixels[-1])
            except ValueError:
                current = vk["sample"](window)
                if (first_launch and len(events) == 1 and events[0][0] == "Apps"
                        and current and current[0] * 2 == frames[-1][1]
                        and current[-1] == pixels[-1] and vk["launcher_sample"](current[2], current[-1])):
                    print("Still on Home after app swipe. Retrying once.", flush=True)
                    route[:0] = [RETRY_APPS, (label, x, y, end, hold, duration)]
                    continue
                save_capture(dest, dict(duration=time.monotonic() - start, frames=frames,
                                        events=events, guest_ns=guest_times, incomplete=True), pixels)
                raise
        if (rapid or trace) and not route and label == "Home":
            # End the burst on Home before the boot-relative charger ripple.
            # Keep recording until it clears. Normal tests still wait in Files.
            duration = max(duration, charger_until - time.monotonic())
        if not (rapid or trace) and stock_drawer and label == "Files":
            # Exercise the charger insertion and keep capturing until the
            # wired charging overlay has cleared. Audit the final frame.
            duration = 9.0
            if charger_until is not None:
                # The VM inserts USB on a boot-relative timer. An earlier
                # Home must not end the observation mid-ripple.
                duration = max(duration, charger_until - time.monotonic())
        if reopen and label.startswith("Reopen ") and (not pixels or not
                vk["launcher_sample"]("AR24", pixels[-1], after_stock_app=True)):
            raise ValueError("Expected Home before reopening an app")
        contact = paced and label.startswith("Scroll ")
        if contact:
            move_ack.append([])
        stamp = time.monotonic()
        send([axis("x", x, 383), axis("y", y, 511), button(True)])
        down_ack.append(time.monotonic() - start)
        points = [(stamp - start, x, y)]
        try:
            if end != y:
                count = moves(y, end, hold)
                for i in range(1, count + 1):
                    until(stamp + hold * i / (count + 1), contact=contact)
                    row = round(y + (end - y) * i / count)
                    points.append((time.monotonic() - start, x, row))
                    send([axis("y", row, 511)])
                    if contact:
                        move_ack[-1].append(time.monotonic() - start)
            until(stamp + hold, contact=contact)
        finally:
            send([button(False)])
        events.append((label, points, time.monotonic() - start))
        if sample_launch and label in ("Settings", "Files", "Clock"):
            # Collect after the response so the scan cannot delay the press.
            # The timeline holds only a short history. Never change the next
            # input deadline to hide the cost of collecting the sample.
            # Settings can evict the touch frame from its history within
            # 1.5 s. Keep polling previews while the native scan runs.
            from concurrent.futures import ThreadPoolExecutor
            until(stamp + .38)
            with ThreadPoolExecutor(max_workers=1) as pool:
                sample = pool.submit(sample_launch, window.obj, guest_times[-1], stamp)
                until(stamp + 1.55)
                launch_timeline[label] = sample.result()
            if time.monotonic() >= stamp + duration - .5:
                raise ValueError("Launch scan overlapped the next gesture")
        if sample_timing and label.startswith("Scroll "):
            delay = (.85 if timeline else 1.7) if trace else 1.4
            until(stamp + delay)
            canvas = (os.getenv("J72T_VM_CANVAS_SNAPSHOT") == "1" and len(timeline)+1 == pairs*2)
            timeline.append(sample_timing(window.obj, guest_times[-1], stamp, canvas=canvas))
            if time.monotonic() >= stamp + duration - .5:
                raise ValueError("FrameTimeline sampling too close to next input")
        until(stamp + duration)
        if first_launch and label == "Settings" and pixels and taskbar_tip(pixels[-1]):
            route.insert(0, TIP_TAP)
    data = dict(duration=time.monotonic() - start, frames=frames, events=events, guest_ns=guest_times)
    if paced:
        if len(move_ack) != 6 or not pending:
            raise ValueError("Missing immediate capture samples")
        data["move_ack"] = move_ack
        data["packed_swipe_frames"] = len(pending)
        for i, fmt in pending.items():
            pixels[i] = vk["rgb_pixels"](fmt, pixels[i])
    data["down_ack"] = down_ack
    if trace:
        data["short_trace"] = True
        data["settled_trace"] = True
        data["late_scan"] = True
    if rapid:
        data["rapid"] = True
    if quick:
        data["quick_contacts"] = True
    if reopen:
        data["reopen"] = True
    elif pairs != 1:
        data["scroll_pairs"] = pairs
    if launch_timeline:
        data["launch_timeline"] = launch_timeline
    if timeline:
        data["timeline"] = timeline
    save_capture(dest, data, pixels)
    skipped = sum((b-a)//2 - 1 for (_, a), (_, b) in zip(frames, frames[1:]))
    print(f"VM buffered tour frames={len(frames)} skipped={skipped}", flush=True)
    return start


# Match the complete icon grid, then independently check the selected gear
# and label. Layouts with and without the keyboard app differ by one column.
STOCK_GRIDS = {
    "73f622cad4858ce876abb4a6171d8b50cc917e30902d878bbb14a007b6f16ae1":
        (168, "77771cd244107169a23ba949f1fd26e11d2fe86cd3d3e1b05b27839e4912a41b"),
    "86c15a4cb4fcef9c1186463c93c8599ffae2be8b1c98fe6123863b21daa96519":
        (118, "de5ee20f269c965a4ff17e941d0061fa04da16770a282a1f8eb9f06786495f72"),
}


def stock_settings_x(rgb):
    if len(rgb) != 384 * 512 * 3:
        raise ValueError("Invalid drawer frame")
    grid = b"".join(rgb[(r*384+50)*3:(r*384+330)*3] for r in range(73, 194))
    layout = STOCK_GRIDS.get(hashlib.sha256(grid).hexdigest())
    if layout is None:
        raise ValueError("Unrecognized stock app grid")
    x, digest = layout
    tile = b"".join(rgb[(r*384+x-21)*3:(r*384+x+22)*3] for r in range(149, 199))
    if hashlib.sha256(tile).hexdigest() != digest:
        raise ValueError("Expected the 635 Settings tile")
    return x
