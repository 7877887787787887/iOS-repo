"""Measure reopened J72t apps separately from the primary cold boot tour."""
import argparse
import json
import os
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
tour = runpy.run_path(str(HERE / "audit-h4-tour.py"))
taps = runpy.run_path(str(HERE / "compare-h4-taps.py"))


def timings(data, first, history, earlier):
    frames = data["frames"]
    stamps = data["guest_ns"]
    route = tour["recorder"]["REOPEN"]
    if (data.get("reopen") is not True or data.get("quick_contacts") is not True
            or data.get("incomplete") or len(data["events"]) != len(route)
            or not 5 <= len(frames) <= 600 or len(stamps) != len(frames)
            or not 0 <= frames[0][0] < frames[-1][0] < data["duration"] < 12
            or not all(type(t) is int and t > 0 for t in stamps)
            or not all(a < b for a, b in zip(stamps, stamps[1:]))
            or not all(a < b and i < j for (a, i), (b, j) in zip(frames, frames[1:]))
            or first["frames"][-1][1] > frames[0][1] or history[:len(earlier)] != earlier
            or not earlier or first["frames"][-1][1] not in {row[0] for row in earlier}):
        raise ValueError("Missing or unrelated reopen capture")
    tour["commit_profile"](history, frames, stamps, 0, len(frames)-1)
    times = [frames[0][0]]
    prev = times[0]
    for (label, points, release), (name, x, y, _, hold, _) in zip(data["events"], route, strict=True):
        if len(points) != 1:
            raise ValueError("Expected one contact per tap")
        t, px, py = points[0]
        if ((label, px, py) != (name, x, y) or not prev < t < release < data["duration"]
                or not hold-.002 <= release-t < .2):
            raise ValueError("Unexpected reopen gesture")
        prev = release
        times.append(t)
    return times + [data["duration"]]


def audit(root):
    def read(path):
        return json.loads((root/path).read_text())

    data = read("reopen/tour.json")
    first = read("tour/tour.json")
    history = read("reopen/commits.json")
    earlier = read("tour/commits.json")
    if first.get("scroll_pairs") != 3 or first.get("quick_contacts") is not True:
        raise ValueError("Missing initial app tour")
    # Verify both the original visits and the link to the same guest.
    original = tour["audit"](root / "tour", stock_drawer=True)
    if any(row["black_frames"] for row in original.values()):
        raise ValueError("Black frame during initial tour")
    bounds = timings(data, first, history, earlier)
    home = lambda img: tour["checks"]["vk"]["launcher_sample"]("AR24", img, after_stock_app=True)
    tests = [home, lambda img: tour["stock_downloads"]("AR24", img), home,
             lambda img: tour["checks"]["clock"]("AR24", img), home]
    result = {}
    prev = prev_seq = None
    cursor = 0
    for idx, (start, stop, test) in enumerate(zip(bounds[:-1], bounds[1:], tests, strict=True)):
        initial = changed = None
        missed = 0
        last = False
        if idx:
            _, x, y = data["events"][idx-1][1][0]
        while cursor < len(data["frames"]) and data["frames"][cursor][0] < stop:
            t, seq = data["frames"][cursor]
            path = root / "reopen" / f"{seq}.rgb"
            if path.is_symlink() or not path.is_file() or path.stat().st_size != 384*512*3:
                raise ValueError("Invalid reopened preview")
            img = path.read_bytes()
            if tour["black"](img):
                raise ValueError("Black frame while reopening")
            if prev_seq is not None:
                missed += (seq-prev_seq)//2 - 1
            if idx in (1, 3) and changed is None and taps["changed"](prev, img, x, y):
                changed = t
            last = test(img)
            if last and initial is None:
                initial = t
            prev, prev_seq = img, seq
            cursor += 1
        if not last or initial is None:
            raise ValueError("Missing final screen at step " + str(idx))
        if idx in (1, 3) and (changed is None or initial < changed):
            raise ValueError("Missing icon response")
        if idx:
            result[("files", "home1", "clock", "home2")[idx-1]] = dict(
                first_ms=round((initial-start)*1000, 2), missed=missed,
                feedback_ms=None if changed is None else round((changed-start)*1000, 2))
    return result


def recent_comparison(left, right, output):
    """Align the two real-time reopen tours, once, at their first tap."""
    import bisect
    import subprocess
    from PIL import Image, ImageDraw, ImageFont

    font = "/usr/share/fonts/truetype/noto/NotoSans-"
    title = ImageFont.truetype(font+"Bold.ttf", 43)
    label = ImageFont.truetype(font+"Bold.ttf", 26)
    small = ImageFont.truetype(font+"Regular.ttf", 22)
    timer = ImageFont.truetype(font+"Bold.ttf", 34)
    pale, dim, blue, mint = "#f5f7ff", "#afc2d8", "#98bcff", "#65e5c3"
    tracks = []
    for path, name, color, x in ((left, "Original", blue, 68), (right, "Updated", mint, 652)):
        stats = audit(path)
        if any(row["missed"] for row in stats.values()):
            raise ValueError("Missing previews during reopen")
        data = json.loads((path/"reopen/tour.json").read_text())
        start = data["events"][0][1][0][0] - .20
        times, frames = zip(*data["frames"])
        if start < times[0]:
            raise ValueError("Missing initial Home frame")
        tracks.append((path, name, color, x, start, data, list(stats.values()), times, frames))
    fps = 60
    count = int(min(r[5]["duration"]-r[4] for r in tracks)*fps)
    base = Image.new("RGB", (1200,1024), "#0d1728")
    pen = ImageDraw.Draw(base)
    pen.text((68,33), "Reopening apps", fill=pale, font=title)
    pen.text((1132,48), "ANDROID 16   /   J72t VM", font=small, anchor="rt", fill=dim)
    pen.line((68,118,1132,118), fill="#30465f", width=2)
    pen.text((600,970), "Real time   /   Tap to matching screen   /   60 fps", font=small, anchor="mt", fill=dim)
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", "1200x1024", "-r", str(fps), "-i", "-", "-an", "-c:v", "libx264",
            "-threads", "3", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", output]
    cache = {}
    with subprocess.Popen(args, stdin=subprocess.PIPE) as ff:
        for n in range(count):
            frame = base.copy()
            draw = ImageDraw.Draw(frame)
            for path, name, color, x, start, data, metrics, times, frames in tracks:
                t = start+n/fps
                i = bisect.bisect_right(times,t)-1
                if x not in cache or cache[x][0] != i:
                    img = Image.frombytes("RGB", (384,512), (path/"reopen"/f"{frames[i]}.rgb").read_bytes())
                    cache[x] = (i, img.resize((480,640), Image.Resampling.LANCZOS))
                frame.paste(cache[x][1], (x,205))
                draw.text((x,151), name, font=label, fill=color)
                prompt, message = "Home", "Ready"
                for (action, points, release), row in zip(data["events"], metrics, strict=True):
                    (stamp, px, py), = points
                    if t < stamp:
                        break
                    prompt = "Return Home" if action == "Home" else action
                    ms = min((t-stamp)*1000, row["first_ms"])
                    message = f"{ms:.0f} ms"
                    if t < release:
                        cx, cy = x+round(px*1.25), 205+round(py*1.25)
                        draw.ellipse((cx-32,cy-32,cx+32,cy+32), outline="#0695ff", width=4)
                draw.text((x+480,156), prompt, font=small, fill=pale, anchor="rt")
                draw.text((x+240,874), message, font=timer, fill=color, anchor="mt")
            draw.rectangle((68,940,1132,944), fill="#283c54")
            draw.rectangle((68,940,68+int(1064*(n+1)/count),944), fill=mint)
            ff.stdin.write(frame.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError("Could not render reopen comparison")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("root", type=Path)
    args.add_argument("--compare", type=Path, help="Second capture directory")
    args.add_argument("--output", type=Path, help="Save a real-time 60 fps comparison")
    opt = args.parse_args()
    if bool(opt.compare) != bool(opt.output):
        args.error("Supply --compare and --output together")
    for key in list(os.environ):
        if key.startswith("J72T_VM_"):
            del os.environ[key]
    os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_HOME_COMPOSER="1",
                      J72T_VM_LAUNCHER_CANVAS="1", J72T_VM_APP_CANVAS="1",
                      J72T_VM_CLOCK_CANVAS="1", J72T_VM_PANEL_TIMING="1")
    if opt.compare:
        recent_comparison(opt.root, opt.compare, opt.output)
    else:
        print(json.dumps(audit(opt.root)))
