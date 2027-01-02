"""Encode an H4 tour at wall-clock speed, optionally showing recorded touches."""
import argparse
import json
import math
import os
import runpy
from pathlib import Path
import subprocess
import tempfile

FPS = 60
WIDTH, HEIGHT = 384, 512


def stamp(seconds):
    minutes, t = divmod(round(seconds * 100), 6000)
    return f"0:{minutes:02d}:{t // 100:02d}.{t % 100:02d}"


def contact_stamp(t):
    # ASS uses centiseconds. Start at the first video sample at or after
    # the event. Round that sample down to a centisecond, never to a
    # previous video frame. Motion faster than 60 Hz takes the last point.
    return stamp((math.ceil(t*FPS)*100//FPS)/100)


def markers(events, trails=False, offset=0., *, contact_only=False):
    # ASS vector circle, 2x preview coordinates. Retain each tap briefly for visibility.
    out = """[Script Info]
ScriptType: v4.00+
PlayResX: 768
PlayResY: 1024
ScaledBorderAndShadow: yes
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Touch,Noto Sans,18,&H66FF8932,&H00FFFFFF,&H14FFFFFF,&H700C0710,0,0,0,0,100,100,0,0,1,3,1,7,0,0,0,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    shape = "m 0 17 b 0 8 8 0 17 0 26 0 34 8 34 17 34 26 26 34 17 34 8 34 0 26 0 17"
    for _, points, up in events:
        for i, (t, x, y) in enumerate(points):
            final = i == len(points) - 1
            end = up if final else points[i+1][0]
            if final and not contact_only:
                end += .32
            fade = r"\fad(0,260)" if final and not contact_only else ""
            timestamp = contact_stamp if contact_only else stamp
            if not (0 <= x < WIDTH and 0 <= y < HEIGHT and 0 <= t <= end < 60):
                raise ValueError("Unexpected tour input")
            if contact_only and timestamp(t+offset) == timestamp(end+offset):
                continue
            if trails and i and not contact_only:
                # Connect only recorded positions, fading each segment separately.
                # A tap has no previous point. Never draw ahead of an input.
                _, prev_x, prev_y = points[i-1]
                path = f"m {2*prev_x} {2*prev_y} l {2*x} {2*y}"
                out += (f"Dialogue: 0,{stamp(t+offset)},{stamp(t+.24+offset)},Touch,,0,0,0,,"
                        + r"{\an7\pos(0,0)\bord4\shad0\3c&HFF8037&\3a&H30&\fad(0,240)\p1}"
                        + path + "\n")
            out += (f"Dialogue: 1,{timestamp(t+offset)},{timestamp(end+offset)},Touch,,0,0,0,,"
                    + r"{\an7\pos(" + f"{2*x-17},{2*y-17})" + fade + r"\p1}" + shape + "\n")
    return out


def timeline(events, duration, *, at_contact=False):
    if [e[0] for e in events] == ["Reopen Files", "Home", "Reopen Clock", "Home"]:
        starts = [0.] + [points[0][0] for _, points, _ in events] + [duration]
        if not all(0 <= a < b < 59 for a, b in zip(starts, starts[1:])):
            raise ValueError("Unexpected recent app timeline")
        return starts, ["Tablet home screen", "Reopen Files", "Return home", "Reopen Clock", "Return home"]
    if [e[0] for e in events[:2]] == ["Apps", "Focus"]:
        # Use one chapter per edit, preserving the individual key markers.
        groups = [("Apps", 1, "Swipe up for apps"), ("Focus", 1, "Show the keyboard"),
                  ("Search", 5, "Type Clock"), ("Delete", 1, "Delete one letter"),
                  ("Clear", 4, "Clear the search"), ("Focus", 1, "Reopen the keyboard"),
                  ("Retype", 5, "Type Clock again"), ("Clock", 1, "Open Clock")]
        if any(e[0] == "Done" for e in events):
            groups.append(("Done", 1, "Dismiss the taskbar tip"))
        groups.append(("Home", 1, "Return home"))
        if [e[0] for e in events] != [name for name, n, _ in groups for _ in range(n)]:
            raise ValueError("Unexpected keyboard actions")
        starts, captions = [0.0], ["Tablet home screen"]
        cursor = 0
        for _, n, label in groups:
            starts.append(events[cursor][1][0][0])
            captions.append(label)
            cursor += n
        starts.append(duration)
        if not all(0 <= a < b < 59 for a, b in zip(starts, starts[1:])):
            raise ValueError("Unexpected keyboard timeline")
        return starts, captions
    retry = len(events) > 1 and events[1][0] == "Retry apps"
    pairs = 3 if len(events) - int(retry) in (13, 14) else 1
    actions = (["Apps", "Settings"] + ["Scroll down", "Scroll up"] * pairs
               + ["Home", "Files", "Home", "Clock", "Home"])
    if len(events) == len(actions) + 1 + int(retry):
        actions.insert(2, "Done")
    if retry:
        actions.insert(1, "Retry apps")
    if [e[0] for e in events] != actions:
        raise ValueError("Unexpected H4 gestures")
    # A quick first swipe can precede the normal 350 ms caption lead.
    # Preserve the input timestamps and keep the first title above zero.
    lead = min(.35, events[0][1][0][0] / 2)
    starts = [0.0] + [e[1][0][0] - (0 if at_contact else lead if i == 0 else .35)
                      for i, e in enumerate(events)] + [duration]
    if not all(0 <= a < b < 59 for a, b in zip(starts, starts[1:])):
        raise ValueError("Unexpected gesture timing")
    captions = ["Tablet home screen", "Swipe up for apps", "Open Settings", "Scroll down",
                "Scroll back up", "Return home", "Open Files", "Return home", "Open Clock", "Return home"]
    if pairs == 3:
        captions[5:5] = ["Scroll down again", "Back to the top", "Final scroll down", "Final scroll up"]
    if "Done" in actions:
        captions.insert(3, "Dismiss the taskbar tip")
    if retry:
        captions.insert(2, "Retry app drawer swipe")
    return starts, captions


def chapters(events, duration, offset=0., *, at_contact=False):
    starts, captions = timeline(events, duration, at_contact=at_contact)
    ticks = [round((offset + t) * 100) for t in starts]
    if offset:
        ticks.insert(0, 0)
        captions.insert(0, "Cold boot")
    result = ";FFMETADATA1\n"
    for label, a, b in zip(captions, ticks[:-1], ticks[1:], strict=True):
        if b <= a:
            raise ValueError("Chapter shorter than the caption time base")
        result += f"[CHAPTER]\nTIMEBASE=1/100\nSTART={a}\nEND={b}\ntitle={label}\n"
    return result


def guide(events, duration, boot=None, *, at_contact=False, metrics=None, motion=None):
    starts, captions = timeline(events, duration, at_contact=at_contact)
    offset = boot["duration"] if boot else 0.
    starts = [offset + s for s in starts]
    duration += offset
    result = markers([]).replace("PlayResY: 1024", "PlayResY: 1200")

    def cue(a, b, style, text):
        return f"Dialogue: 0,{stamp(a)},{stamp(b)},Touch,,0,0,0,,{{\\bord0\\shad0\\alpha&H00&{style}}}{text}\n"

    result += cue(0, duration, r"\pos(30,14)\b1\fs29\c&HF3F5F7&", "Android 16")
    result += cue(0, duration, r"\an9\pos(738,16)\fs24\c&HE1DBCB&", "J72t VM    /    Real time")
    if boot:
        first = boot["frames"][0][0]
        home = boot["home"]
        result += cue(0, first, r"\an5\pos(384,528)\fs54\b1\c&HFFFFFF&", "Starting Android 16")
        result += cue(0, first, r"\an5\pos(384,600)\fs30\c&HE1DBCB&", "Waiting for the first display frame")
        style = r"\pos(30,1111)\b1\fs43\c&HFFFFFF&"
        if "locked" in boot:
            swipe = boot["events"][0][1][0][0]
            result += cue(0, boot["locked"], style, "Cold boot")
            result += cue(boot["locked"], swipe, style, "Lock screen")
            result += cue(swipe, home, style, "Swipe up")
        else:
            result += cue(0, home, style, "Cold boot")
        result += cue(home, offset, r"\pos(30,1111)\b1\fs43\c&HFFFFFF&", f"Home visible at {home:.2f} s")
        for k in range(math.ceil(offset * 10)):
            a, b = k / 10, min(offset, (k+1) / 10)
            result += cue(a, b, r"\an9\pos(738,1117)\b1\fs32\c&HE1E77D&", f"{a:.1f} s")
        result += cue(0, offset, r"\pos(0,0)\p1\c&H544236&", "m 30 1170 l 734 1170 734 1175 30 1175")
    if motion is not None and not at_contact:
        raise ValueError("Swipe measurements need contact alignment")
    swipes = iter(motion) if motion is not None else None
    for i, (label, a, b) in enumerate(zip(captions, starts, starts[1:])):
        result += cue(a, b, r"\pos(30,1111)\b1\fs43\c&HFFFFFF&", label)
        count = "HOME" if not i else f"{i:02d}  /  {len(captions)-1:02d}"
        style = r"\an9\pos(738,1120)\b1\fs26\c&HE1E77D&"
        event = metrics.get(events[i-1][0]) if i and metrics else None
        if i and swipes is not None and events[i-1][0].startswith("Scroll "):
            delay = next(swipes, None)
            if delay is None or not 0 < delay < (b-a)*1000:
                raise ValueError("Missing or invalid list motion")
            result += cue(a, a+delay/1000, style, "Touch")
            result += cue(a+delay/1000, b, style, f"First movement  {delay:.0f} ms")
        elif event:
            first, screen = event["response"], event["screen"]
            if not 0 < first <= screen < b-a or event["missed"] or event["screen_missed"]:
                raise ValueError("Incomplete rapid response evidence")
            result += cue(a, a+first, style, "Tap")
            if screen > first:
                result += cue(a+first, a+screen, style, f"Icon  {first*1000:.0f} ms")
            result += cue(a+screen, b, style, f"Icon  {first*1000:.0f} ms     Screen  {screen*1000:.0f} ms")
        else:
            result += cue(a, b, style, count)
    if swipes is not None and list(swipes):
        raise ValueError("Extra swipe timing")
    step = round(710 / len(captions))
    for i in range(len(captions)):
        x = 30 + step * i
        shape = f"m {x} 1170 l {x+step-6} 1170 {x+step-6} 1175 {x} 1175"
        if i:
            result += cue(offset, starts[i], r"\pos(0,0)\p1\c&H544236&", shape)
        result += cue(starts[i], duration, r"\pos(0,0)\p1\c&HE1E77D&", shape)
    return result


def wide_guide(events, duration, *, at_contact=False):
    starts, labels = timeline(events, duration, at_contact=at_contact)
    result = markers([]).replace("PlayResX: 768", "PlayResX: 1920").replace("PlayResY: 1024", "PlayResY: 1080")

    def cue(a, b, style, text):
        return f"Dialogue: 0,{stamp(a)},{stamp(b)},Touch,,0,0,0,,{{\\bord0\\shad0\\alpha&H00&{style}}}{text}\n"

    def caption(a, b, x, y, size, color, text, bold=False):
        return cue(a, b, rf"\pos({x},{y})\b{int(bold)}\fs{size}\c&H{color}&", text)

    def bar(a, b, x, y, w, h, color):
        return cue(a, b, rf"\pos(0,0)\p1\c&H{color}&", f"m {x} {y} l {x+w} {y} {x+w} {y+h} {x} {y+h}")

    mint, white, muted, rail = "DDEB7F", "FFFAF5", "D7BAA9", "50372B"
    result += caption(0, duration, 110, 90, 34, mint, "ANDROID 16     /     J72t VM", True)
    result += caption(0, duration, 110, 146, 43, white, "One UI-inspired tablet layout")
    result += bar(0, duration, 110, 251, 762, 2, rail)
    if "Type Clock" in labels:
        sections = [(0, "Home and apps"), (2, "Keyboard"), (4, "Edit search"),
                    (6, "Repeat search"), (8, "Clock")]
    else:
        sections = [(0, "Home and apps"), (2, "Settings"), (labels.index("Scroll down"), "Scrolling"),
                    (labels.index("Open Files"), "Files"), (labels.index("Open Clock"), "Clock")]
    for i, (label, a, b) in enumerate(zip(labels, starts, starts[1:])):
        result += caption(a, b, 104, 302, 90, white, label, True)
        for j, (first, name) in enumerate(sections):
            active = first <= i and (j == len(sections)-1 or i < sections[j+1][0])
            y = 486 + j * 76
            if active:
                result += bar(a, b, 110, y + 7, 6, 36, mint)
            # Display the chapter time to the nearest second.
            result += caption(a, b, 144, y+4, 34, mint if active else muted,
                              f"0:{round(starts[first]):02d}")
            result += caption(a, b, 278, y, 41, white if active else muted, name, active)
        step = round(770 / len(labels))
        for k in range(len(labels)):
            result += bar(a, b, 110 + k*step, 933, step-8, 6, mint if k <= i else rail)
    result += caption(0, duration, 110, 965, 31, muted, "Real time   /   Blue marks show touch input")
    return result


def visual_timeline(boot):
    frames = boot["frames"]
    if (not 1 <= len(frames) <= 600 or not 0 < frames[0][0] <= boot["home"]
            <= boot["duration"] <= 65
            or not any(t == boot["home"] for t, _ in frames)
            or not all(0 < t <= boot["duration"] and type(seq) is int and seq > 0 and not seq % 2
                       for t, seq in frames)
            or not all(a[0] < b[0] and a[1] < b[1] for a, b in zip(frames, frames[1:]))):
        raise ValueError("Invalid cold boot capture")
    return boot["duration"]


def boot_timeline(boot):
    if not boot["home"] <= boot["focus"] <= boot["duration"]:
        raise ValueError("Missing focus confirmation after Home")
    return visual_timeline(boot)


def keyguard_timeline(boot):
    """A visual diagnostic only. No claim about input focus or service identity."""
    duration = visual_timeline(boot)
    if (boot["trial"] not in ("635", "638", "639", "640", "641", "642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") or not 1 <= len(boot["events"]) <= 2
            or not any(t == boot["locked"] for t, _ in boot["frames"])
            or not 0 < boot["boot_checked"] < boot["home"]):
        raise ValueError("Missing keyguard evidence")
    previous = max(boot["locked"], boot["boot_checked"])
    for name, points, release in boot["events"]:
        if (name != "Swipe" or len(points) != 21
                or not previous < points[0][0] < points[-1][0] < release < boot["home"]
                or not all(x == 192 and y == 410 - i*16 for i, (_, x, y) in enumerate(points))
                or not all(a[0] < b[0] for a, b in zip(points, points[1:]))):
            raise ValueError("Unexpected lock screen input")
        previous = release
    return duration


def paced_slots(frames, stamps, offset=0.):
    """Present captured frames once in order, with at most one extra tick of buffering.

    Host polling jitters around refresh boundaries. Prefer guest intervals when
    choosing between the next two output ticks. Keep a gap for a guest
    interval of 28 ms or more even during an irregular launch burst.
    """
    if (not frames or len(frames) != len(stamps)
            or any(type(t) is not int or t <= 0 for t in stamps)
            or any(a >= b for a,b in zip(stamps, stamps[1:]))
            or any(a[0] >= b[0] for a,b in zip(frames,frames[1:]))):
        raise ValueError("Missing or inconsistent guest frame timestamps")
    parents = []
    costs = {}
    for i, (t, _) in enumerate(frames):
        first = math.ceil((offset+t)*FPS)
        if not i:
            costs = {first: (0,0), first+1: (0,1)}
            continue
        delta = stamps[i]-stamps[i-1]
        interval = (delta*FPS+500_000_000)//1_000_000_000
        target = max(1, interval)
        step = 2 if delta >= 28_000_000 else 1
        choices = {}
        for slot in (first, first+1):
            # Prefer the guest cadence, then the smallest total delay.
            options = [((errors + abs(slot-prev-target), delay + slot-first), prev)
                       for prev,(errors,delay) in costs.items() if slot-prev >= step]
            if options:
                choices[slot] = min(options)
        if not choices:
            raise ValueError("Guest burst cannot fit the one-frame buffer")
        parents.append({slot: prev for slot,(_,prev) in choices.items()})
        costs = {slot: cost for slot,(cost,_) in choices.items()}
    result = [min(costs, key=costs.get)]
    for previous in reversed(parents):
        result.append(previous[result[-1]])
    return result[::-1]


def home_slots(frames, stamps):
    """The static Home preview is already on screen at video time zero."""
    if not frames or not 0 <= frames[0][0] <= 1/FPS:
        raise ValueError("Missing initial Home preview")
    # Anchor the preview before solving. Otherwise rounding a few microseconds
    # up to tick 1 can crowd the next two frames out of the one-tick buffer.
    samples = [(0., frames[0][1]), *frames[1:]]
    return paced_slots(samples, stamps)


def rapid_metrics(folder):
    if folder.name != "tour":
        raise ValueError("Expected the original rapid tour folder")
    compare = runpy.run_path(str(Path(__file__).with_name("compare-h4-taps.py")))
    capture = compare["Capture"](folder.parent, allow_rapid=True)
    flags = ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "CLOCK_CANVAS")
    saved = {"J72T_VM_"+name: os.getenv("J72T_VM_"+name) for name in flags}
    try:
        os.environ.update({name: "1" for name in saved})
        compare["app_screens"](capture)
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    return capture.metrics


def render(folder, output, clean, guided=False, wide=False, cold=False, keyguard=False,
           paced=False, contact_only=False, motion_log=None):
    if keyguard and cold:
        raise ValueError("Select a single boot recording type")
    cold = cold or keyguard
    if cold and (clean or wide):
        raise ValueError("Cold boot uses the portrait guide")
    boot = json.loads((folder / "tour.json").read_text()) if cold else None
    timeline_check = keyguard_timeline if keyguard else boot_timeline
    offset = timeline_check(boot) if cold else 0.
    if cold:
        folder = folder / "tour"
        guided = True
    guided = guided or wide
    data = json.loads((folder / "tour.json").read_text())
    motion = None
    if motion_log is not None:
        if clean or wide or not (contact_only and guided and data.get("rapid")):
            raise ValueError("Motion timing requires a guided rapid contact recording")
        drag = runpy.run_path(str(Path(__file__).with_name("audit-h4-drag.py")))
        # Recheck the log, input path and unmarked pixels before adding overlays.
        tracked = drag["audit"](motion_log, folder.parent)
        motion = [tracked["swipes"][key]["first_motion_ms"] for key in drag["spacing"]["KEYS"]]
    frames = data["frames"]
    duration = data["duration"]
    if not (2 <= len(frames) <= 1600 and 0 < duration < 59 and
            all(0 <= t <= duration and type(seq) is int and seq > 0 for t, seq in frames) and
            all(a[0] < b[0] and a[1] < b[1] for a, b in zip(frames, frames[1:]))):
        raise ValueError("Expected a monotonic preview recording")
    with tempfile.TemporaryDirectory() as tmp:
        filters = "scale=768:1024:flags=lanczos"
        if not clean:
            touches = markers(data["events"], trails=guided, offset=offset, contact_only=contact_only)
            if keyguard:
                touches += markers(boot["events"], trails=True, contact_only=contact_only)[len(markers([])):]
            (Path(tmp) / "touch.ass").write_text(touches)
            filters += ",ass=touch.ass"
        metadata = []
        if guided:
            (Path(tmp) / "chapters.txt").write_text(chapters(data["events"], duration, offset, at_contact=contact_only))
            metadata = ["-f", "ffmetadata", "-i", "chapters.txt", "-map", "0:v:0", "-map_chapters", "1"]
            metrics = None
            if contact_only and data.get("rapid") and not wide:
                metrics = rapid_metrics(folder)
            layout = (wide_guide(data["events"], duration, at_contact=contact_only) if wide else
                      guide(data["events"], duration, boot, at_contact=contact_only, metrics=metrics, motion=motion))
            (Path(tmp) / "guide.ass").write_text(layout)
            pad = "1920:1080:1032:28" if wide else "768:1200:0:60"
            filters += f",pad={pad}:0x101B2B,ass=guide.ass"
        args = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "384x512", "-r", str(FPS), "-i", "-", *metadata, "-an", "-vf", filters, "-c:v", "libx264",
                "-threads", "3", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "15",
                "-movflags", "+faststart", "-metadata", "title=J72t Android 16 | VM navigation", output.absolute()]
        times = [offset+t for t, _ in frames]
        if paced:
            stamps = data.get("guest_ns", [])
            slots = paced_slots(frames, stamps, offset) if cold else home_slots(frames, stamps)
            if slots[-1] >= math.ceil((duration+offset)*FPS):
                raise ValueError("Final preview falls outside recording")
            original = [math.ceil(t*FPS) for t in times]
            print("Navigation previews", len(slots), "original slot collisions",
                  len(slots)-len(set(original)), "paced collisions", len(slots)-len(set(slots)))
            times = [slot/FPS for slot in slots]
        timeline_files = [(t, folder / f"{seq}.rgb") for t, (_,seq) in zip(times, frames, strict=True)]
        if paced and not cold and times[0] > 0:
            # The first sample is a static preview of Home when recording begins.
            if frames[0][0] > 1/FPS:
                raise ValueError("Missing initial Home preview")
            timeline_files[0] = (0., timeline_files[0][1])
        if cold:
            timeline_files = ([(0., None)] +
                              [(t, folder.parent / f"{seq}.rgb") for t, seq in boot["frames"]] +
                              timeline_files)
        with subprocess.Popen(args, cwd=tmp, stdin=subprocess.PIPE) as process:
            index = 0
            loaded = -1
            for n in range(math.ceil((offset + duration) * FPS)):
                while index + 1 < len(timeline_files) and timeline_files[index + 1][0] <= n / FPS:
                    index += 1
                if index != loaded:
                    path = timeline_files[index][1]
                    image = path.read_bytes() if path else b"\x10\x1b\x2b" * (WIDTH * HEIGHT)
                    if len(image) != WIDTH * HEIGHT * 3:
                        raise ValueError("Incomplete frame")
                    loaded = index
                process.stdin.write(image)
            process.stdin.close()
            if process.wait():
                raise RuntimeError("Tour encoding failed")
    print(f"Encoded {duration + offset:.2f}s from {len(timeline_files) - int(cold)} preview samples")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--contact-only", action="store_true",
                        help="Draw a single marker during recorded contacts without a fading trail")
    parser.add_argument("--motion-log", type=Path,
                        help="Show touch to first list movement for each swipe using its original log ZIP")
    parser.add_argument("--paced", action="store_true",
                        help="Buffer navigation previews by up to one tick using guest cadence")
    parser.add_argument("--boot", action="store_true", help="Include the recorded cold boot before navigation")
    parser.add_argument("--keyguard", action="store_true", help="Show the first-boot swipe in a visual diagnostic")
    parser.add_argument("--guided", action="store_true", help="Caption each gesture outside the screen")
    parser.add_argument("--wide", action="store_true", help="Show gesture and chapter cues next to the tablet")
    args = parser.parse_args()
    if args.contact_only and args.clean:
        parser.error("Clean mode has no touch markers")
    if args.wide and args.clean:
        parser.error("--wide includes touch markers and cannot be combined with --clean")
    render(args.folder, args.output, args.clean, args.guided, args.wide, args.boot, args.keyguard,
           args.paced, args.contact_only, args.motion_log)
