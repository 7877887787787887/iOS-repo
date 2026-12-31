"""Audit raw reduced-motion H4 tour previews before encoding or touch overlays."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy

here = Path(__file__).resolve().parent
checks = runpy.run_path(str(here / "h4-input-check.py"))
tour = runpy.run_path(str(here / "record-h4-tour.py"))["TOUR"]
size = 384 * 512 * 3


def black(rgb):
    # Allow for persistent taskbar and status icons and black-edge noise.
    # Count dark channel bytes over the central 420 rows. DeskClock blue
    # (#1a237e) and the Home wallpaper must not count as black.
    body = rgb[40*1152:460*1152]
    return body.translate(DARK).count(1) >= len(body) * .99


DARK = bytes(int(i < 16) for i in range(256))


def timings(data):
    frames, events, duration = data["frames"], data["events"], data["duration"]
    if (not 2 <= len(frames) <= 1600 or not 0 < duration < 59 or len(events) != len(tour)
            or not all(0 <= t < duration and type(k) is int and k > 0 and not k % 2 for t, k in frames)
            or not all(a < b and u < v for (a, u), (b, v) in zip(frames, frames[1:]))):
        raise ValueError("Incomplete preview timeline")
    times = [frames[0][0]]
    prev = times[0]
    for (label, points, up), (name, x, y, end, _, _) in zip(events, tour):
        if (label != name or len(points) != (1 if y == end else 13)
                or not prev < points[0][0] <= points[-1][0] < up < duration):
            raise ValueError("Unexpected gesture order")
        for i, (stamp, px, py) in enumerate(points):
            if (px != x or py != round(y + (end-y)*i/12)
                    or (i and stamp <= points[i-1][0])):
                raise ValueError("Unexpected touch path")
        times.append(points[0][0])
        prev = up
    return times + [duration]


def audit(folder):
    data = json.loads((folder / "tour.json").read_text())
    times = timings(data)
    frames = data["frames"]
    home = checks["vk"]["launcher_sample"]
    settings = checks["settings_uncovered"]
    tests = [home, checks["drawer"], settings, None, settings, home,
             checks["downloads"], home, checks["clock"], home]
    names = ["start", "drawer", "settings", "down", "up", "home1", "files", "home2", "clock", "home3"]
    cursor = 0
    summary = {}
    for name, test, start, stop in zip(names, tests, times, times[1:]):
        first = None
        last = False
        content = set()
        dark = count = 0
        while cursor < len(frames) and frames[cursor][0] < stop:
            t, seq = frames[cursor]
            path = folder / f"{seq}.rgb"
            if not path.is_file() or path.is_symlink() or path.stat().st_size != size:
                raise ValueError("Invalid preview")
            rgb = path.read_bytes()
            cursor += 1
            if len(rgb) != size:
                raise ValueError("Short preview")
            blank = black(rgb)
            if blank:
                count += 1
                dark += (frames[cursor][0] if cursor < len(frames) else stop) - t
            if name in ("down", "up"):
                key = hashlib.sha256(rgb[60*1152:446*1152]).digest()
                content.add(key)
            if test:
                last = not blank and test("AR24", rgb)
                if last and first is None:
                    first = t
            else:
                last = not settings("AR24", rgb) and not blank
        if not last or (test and first is None):
            raise ValueError("Missing final screen for " + name)
        row = {"black_ms": round(dark * 1000, 1), "black_frames": count}
        if first is not None:
            row["first_ms"] = round((first-start)*1000, 1)
        if name == "settings":
            initial = hashlib.sha256(rgb[60*1152:446*1152]).digest()
        if name in ("down", "up"):
            if len(content) < 3 or (initial == key) != (name == "up"):
                raise ValueError("Unconfirmed scroll and return")
            row["distinct_content"] = len(content)
        summary[name] = row
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--require-clear", action="store_true")
    parser.add_argument("--clock-canvas", action="store_true")
    args = parser.parse_args()
    for k in list(os.environ):
        if k.startswith("J72T_VM_"):
            del os.environ[k]
    os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_LAUNCHER_CANVAS="1", J72T_VM_APP_CANVAS="1")
    if args.clock_canvas:
        os.environ["J72T_VM_CLOCK_CANVAS"] = "1"
    result = audit(args.folder)
    print(json.dumps(result, indent=2))
    if args.require_clear and any(row["black_frames"] for row in result.values()):
        raise SystemExit("Black preview during navigation")
