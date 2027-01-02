"""Compare raw H4 previews around the same three launcher taps at real speed."""
import argparse
import bisect
import json
import os
import re
from pathlib import Path
import runpy
import subprocess
import zipfile

APPS = ("Settings", "Files", "Clock")
RATE = 60
PRE = .75
SECONDS = 4


def changed(previous, current, x, y):
    # The same 23 x 23 green samples on the 2-pixel preview grid every time.
    # Return a local change, never an estimate of application readiness.
    if len(previous) != 384*512*3 or len(current) != len(previous):
        raise ValueError("Invalid VM preview size")
    if not (22 <= x < 362 and 22 <= y < 490):
        raise ValueError("Touch outside the comparison area")
    start = ((y//2-11)*2*384 + (x//2-11)*2)*3+1
    return sum(abs(previous[pos] - current[pos]) > 6
               for row in range(23) for pos in range(start+row*2304, start+row*2304+138, 6)) >= 5


class Capture:
    def __init__(self, path, *, allow_rapid=False):
        self.archive = zipfile.ZipFile(path) if path.is_file() else None
        self.path = path
        data = json.loads(self.read("tour.json"))
        frames = data["frames"]
        self.stamps = data.get("guest_ns", [])
        self.times = [t for t, seq in frames]
        self.seq = [seq for t, seq in frames]
        if (data.get("incomplete") or not 2 <= len(frames) <= 1600
                or not all(0 <= t < data["duration"] and type(k) is int and k > 0 and k%2 == 0
                           for t, k in frames)
                or any(t >= u or k >= l for (t,k), (u,l) in zip(frames, frames[1:]))):
            raise ValueError("Unexpected capture timeline")
        self.metrics = {}
        self.rapid = data.get("rapid", False)
        self.trace = data.get("short_trace", False)
        abbreviated = self.rapid or self.trace
        if abbreviated:
            if not allow_rapid:
                raise ValueError("Rapid samples are shorter than the isolated comparison windows")
            audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-tour.py")))
            audit["timings"](data, stock_drawer=True, settings_x=118)
        events = data["events"]
        for index, (name, points, release) in enumerate(events):
            if name not in APPS:
                continue
            (t, x, y), = points
            stop = events[index+1][1][0][0]
            limit = stop if abbreviated else t+SECONDS-PRE
            if name in self.metrics or not self.times[0] <= t-PRE < t < release < t+.2 < limit <= stop:
                raise ValueError("Expected one isolated tap per application")
            first = bisect.bisect_left(self.times, t)
            prev = self.frame(first-1)
            for i in range(first, bisect.bisect_left(self.times, stop)):
                rgb = self.frame(i)
                if changed(prev, rgb, x, y):
                    self.metrics[name] = dict(t=t, x=x, y=y, release=release, stop=stop,
                                              response=self.times[i]-t, seq=self.seq[i],
                                              missed=(self.seq[i]-self.seq[first-1])//2-(i-first+1))
                    break
                prev = rgb
        if tuple(self.metrics) != APPS:
            raise ValueError("Missing gesture or local change")

    def read(self, filename):
        path = "tour/" + filename
        return self.archive.read(path) if self.archive else (self.path/path).read_bytes()

    def frame(self, i):
        return self.read(str(self.seq[i]) + ".rgb")


def screen_timing(capture, event, i):
    """Keep waiting on a static splash visible and label any missing previews."""
    start = event["t"]
    first = bisect.bisect_left(capture.times, start)
    if first == 0 or i < first or capture.times[i]-start < event["response"]:
        raise ValueError("Missing launch onset or inconsistent screen time")
    stamps = [start, *capture.times[first:i+1]]
    missing = (capture.seq[i]-capture.seq[first-1])//2-(i-first+1)
    return dict(screen=stamps[-1]-start, screen_missed=missing,
                preview_gap=max(b-a for a,b in zip(stamps,stamps[1:])))


def content_interval(capture, event, end):
    """Longest identical central image between icon feedback and the first layout.

    Ignore status and taskbar updates. A single changed byte in the crop
    stops the clock, so tiny animation changes still count as updates.
    """
    first = capture.seq.index(event["seq"])
    if (end < first or end >= len(capture.seq)
            or capture.times[end] >= event["stop"]
            or capture.seq[end] - capture.seq[first] != 2*(end-first)
            or event["missed"]):
        raise ValueError("Incomplete launch capture")
    previous = None
    start = first
    longest = (first, first)
    for j in range(first, end+1):
        rgb = capture.frame(j)
        if len(rgb) != 384*512*3:
            raise ValueError("Unexpected preview size")
        region = rgb[48*384*3:432*384*3]
        if region != previous or j == end:
            a, b = longest
            if capture.times[j]-capture.times[start] > capture.times[b]-capture.times[a]:
                longest = start, j
            start, previous = j, region
    return longest


def longest_content_hold(capture, event, end):
    start, stop = content_interval(capture, event, end)
    return capture.times[stop]-capture.times[start]


def hold_layers(cap, event, records, commits, layout):
    """Split the longest unchanged center by the layout visible until the next preview."""
    a, b = content_interval(cap, event, event["layout_index"])
    duration = {}
    for i in range(a, b):
        seq = cap.seq[i]
        if seq not in records or seq not in commits:
            raise ValueError("Missing presentation during hold")
        _, _, start, end, client, present, done, _, key, layers = records[seq]
        row = commits[seq]
        if (client or not 0 < start <= end <= present <= row[2] <= done
                or row[4] != cap.stamps[i] or layout([tuple(x) for x in layers]) != key):
            raise ValueError("Inconsistent presentation during hold")
        duration[key] = duration.get(key, 0.) + cap.times[i+1]-cap.times[i]
    return dict(first_ms=round((cap.times[a]-event["t"])*1000, 2),
                last_ms=round((cap.times[b]-event["t"])*1000, 2),
                hold_ms=round((cap.times[b]-cap.times[a])*1000, 2),
                frames=b-a, layout_ms={k:round(t*1000, 2) for k,t in duration.items()})


def app_screens(capture):
    """Use the same pre-overlay screen checks as the stock app tour."""
    audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-tour.py")))
    tests = dict(Settings=audit["checks"]["settings_uncovered"], Files=audit["stock_downloads"],
                 Clock=audit["checks"]["clock"])
    for app, event in capture.metrics.items():
        t = event["t"]
        end = min(bisect.bisect_right(capture.times, t+SECONDS-PRE-1/RATE),
                  bisect.bisect_left(capture.times, event["stop"]))
        for i in range(bisect.bisect_left(capture.times, t), end):
            rgb = capture.frame(i)
            if tests[app]("AR24", rgb) and not audit["black"](rgb):
                event.update(screen_timing(capture, event, i), layout_index=i)
                break
        else:
            raise ValueError("No matching app layout in comparison interval for " + app)


def feedback_phase(event, frame_ns, commits, records, ack=None):
    """Match the actual changing preview to a unique guest presentation.

    Host contact and QMP times stay separate from all guest intervals.
    The preview precedes flip and does not measure physical scanout.
    """
    if event["missed"]:
        raise ValueError("Missing previews before touch feedback")
    seq = event["seq"]
    candidates = [r for r in commits if r[0] == seq]
    if len(candidates) != 1:
        raise ValueError("Missing or ambiguous feedback commit")
    commit = candidates[0]
    if (len(commit) != 7 or commit[1] != 0x31544b56 or commit[4] != frame_ns
            or any(type(t) is not int or t <= 0 for t in commit[2:])
            or commit[2:] != sorted(commit[2:])):
        raise ValueError("Invalid feedback timestamps")
    submission = commit[2]
    matches = [r for r in records if r[5] <= submission <= r[6]]
    if len(matches) != 1 or matches[0][0] != seq:
        raise ValueError("Missing or ambiguous composer interval")
    _, _, begin, end, target, present, _, _, route, layers = matches[0]
    layout = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))["screen_layout"]
    if (not 0 < begin <= end <= present or target or route != "home"
            or layout([tuple(layer) for layer in layers]) != route):
        raise ValueError("Expected direct Home composition")
    report = dict(seq=seq, contact_to_preview_ms=round(event["response"]*1000, 3),
                  validate_to_present_ms=round((present-begin)/1e6, 3),
                  validate_to_copy_end_ms=round((commit[5]-begin)/1e6, 3),
                  submit_to_flip_ms=round((commit[6]-submission)/1e6, 3))
    if ack is not None:
        if not event["t"] <= ack <= event["release"]:
            raise ValueError("Invalid input acknowledgement")
        report["qmp_round_trip_ms"] = round((ack-event["t"])*1000, 3)
    return report


def feedback_phases(cap, logs, *, holds=False):
    data = json.loads(cap.read("tour.json"))
    with zipfile.ZipFile(logs) as bundle:
        if data != json.loads(bundle.read("tour/tour.json")):
            raise ValueError("Recording and logs belong to different runs")
        names = [n for n in bundle.namelist() if re.fullmatch(r"frames[0-9]+[.]log", n)]
        if len(names) != 1:
            raise ValueError("Expected one composer history")
        records = json.loads(bundle.read(names[0]))
        commits = json.loads(bundle.read("tour/commits.json"))
    acks = data.get("down_ack")
    if acks is not None and len(acks) != len(data["events"]):
        raise ValueError("Incomplete input acknowledgements")
    if len(cap.stamps) != len(cap.seq):
        raise ValueError("Missing preview clock")
    phases = {}
    if holds:
        layout = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))["screen_layout"]
        frames = {r[0]: r for r in records}
        submitted = {r[0]: r for r in commits}
        if len(frames) != len(records) or len(submitted) != len(commits):
            raise ValueError("Duplicate presentation in hold history")
    for i, (name, _, _) in enumerate(data["events"]):
        if name in cap.metrics:
            e = cap.metrics[name]
            stamp = cap.stamps[cap.seq.index(e["seq"])]
            phases[name] = feedback_phase(e, stamp, commits, records, None if acks is None else acks[i])
            if holds:
                phases[name]["center"] = hold_layers(cap, e, frames, submitted, layout)
    return phases


def response_window(cap, event, *, rapid=False):
    """Preserve contact at frame 30 and leave room before the next rapid gesture."""
    start = event["t"] - .5
    ticks = 126 if rapid else 180
    stop = start + ticks/RATE
    if rapid and (stop > event["stop"] or event["screen"] > 1.5):
        raise ValueError("Launch too long for a rapid excerpt")
    first = bisect.bisect_right(cap.times, start) - 1
    end = bisect.bisect_left(cap.times, stop)
    if (first < 0 or end == len(cap.times) or len(cap.times) != len(cap.stamps)
            or not 0 <= event["response"] <= event["screen"] <= 2.4
            or event["missed"] or event["screen_missed"]
            or any(cap.seq[i] != cap.seq[i-1]+2 for i in range(first+1, end+1))):
        raise ValueError("Need continuous input-to-screen coverage and a settled app")
    # Carry the last pre-roll image forward. Retain every transition from
    # contact through the first matching screen, including real stalls.
    api = runpy.run_path(str(Path(__file__).with_name("render-h4-tour.py")))
    frames = [(cap.times[i]-start, cap.seq[i]) for i in range(first+1, end)]
    slots = api["paced_slots"](frames, cap.stamps[first+1:end])
    return [first+bisect.bisect_right(slots, i) for i in range(ticks)]


def response_video(cap, output):
    """Three real-time launch excerpts with timings from unannotated samples."""
    from PIL import Image, ImageDraw, ImageFont

    windows = {app: response_window(cap, cap.metrics[app]) for app in APPS}
    def font(size, weight="Bold"):
        return ImageFont.truetype(f"/usr/share/fonts/truetype/noto/NotoSans-{weight}.ttf", size)
    title, small, value = font(38), font(23, "Medium"), font(36)
    white, mint, dim = "#f6f9ff", "#71ebc5", "#b1c4da"
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", "768x1248", "-r", str(RATE), "-i", "-", "-an", "-c:v", "libx264", "-threads", "3",
            "-preset", "veryfast", "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart", output]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as ff:
        for number, app in enumerate(APPS, 1):
            e = cap.metrics[app]
            base = Image.new("RGB", (768, 1248), "#101b2b")
            d = ImageDraw.Draw(base)
            d.text((28, 37), app, font=title, fill=white, anchor="lm")
            d.text((740, 37), f"J72t VM    /    1×    /    {number} of 3", font=small, fill=dim, anchor="rm")
            for x, label in zip((28, 273, 513), ("From tap", "First change", "App screen")):
                d.text((x, 1135), label, font=small, fill=dim, anchor="lm")
            previous = None
            for i, index in enumerate(windows[app]):
                if index != previous:
                    screen = Image.frombytes("RGB", (384,512), cap.frame(index)).resize(
                        (768,1024), Image.Resampling.LANCZOS)
                    previous = index
                frame = base.copy()
                frame.paste(screen, (0, 76))
                pen = ImageDraw.Draw(frame)
                elapsed = i / RATE - .5
                if 0 <= elapsed < e["release"]-e["t"]:
                    x, y = 2*e["x"], 76+2*e["y"]
                    pen.ellipse((x-40, y-40, x+40, y+40), outline="#0084ff", width=6)
                clock = "Ready" if elapsed < 0 else f"{elapsed:.2f} s"
                pen.text((28,1184), clock, font=value, fill=white, anchor="lm")
                for x, key in ((273, "response"), (513, "screen")):
                    shown = cap.times[index] >= e["t"] + e[key] - 1e-8
                    text = f'{e[key]*1000:.0f} ms' if key == "response" else f'{e[key]:.2f} s'
                    pen.text((x,1184), text if shown else "—", font=value, fill=mint, anchor="lm")
                pen.rectangle((28,1222,740,1226), fill="#344b63")
                pen.rectangle((28,1222,28+round(712*(i+1)/(3*RATE)),1226), fill=mint)
                ff.stdin.write(frame.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError("Response encoding failed")


def render(captures, output, *, screens=False):
    from PIL import Image, ImageDraw, ImageFont

    if any(c.trace for c in captures) or len({c.rapid for c in captures}) != 1:
        raise ValueError("Compare matching capture routes without timing scans")
    rapid = captures[0].rapid
    windows = {}
    if rapid:
        for app in APPS:
            for n, cap in enumerate(captures):
                windows[app,n] = response_window(cap,cap.metrics[app],rapid=True)
    total = len(windows[APPS[0],0]) if rapid else RATE*SECONDS
    width, height = 1200, 1024
    fontdir = "/usr/share/fonts/truetype/noto/"
    def font(size, weight="Regular"):
        return ImageFont.truetype(fontdir+"NotoSans-"+weight+".ttf", size)
    title, label, number, small = font(49, "Bold"), font(26, "Bold"), font(35, "Bold"), font(21, "Medium")
    pale, dim, mint, blue = "#f5f7ff", "#afc2d8", "#65e5c3", "#98bcff"
    args = ["ffmpeg", "-nostdin", "-loglevel", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
            "-s", f"{width}x{height}", "-r", str(RATE), "-i", "-", "-an", "-c:v", "libx264",
            "-threads", "3", "-preset", "veryfast", "-crf", "15", "-pix_fmt", "yuv420p", "-movflags", "+faststart", output]
    with subprocess.Popen(args, stdin=subprocess.PIPE) as ff:
        for j, app in enumerate(APPS):
            base = Image.new("RGB", (width,height), "#0d1728")
            d = ImageDraw.Draw(base)
            d.text((68, 29), app, font=title, fill=pale)
            d.text((1132, 43), "ANDROID 16   /   J72t VM    •    0%d   /   03" % (j+1), font=small, fill=dim, anchor="rt")
            d.line((68,118,1132,118), fill="#30465f", width=2)
            metric = "Tap to first matching app screen" if screens else "First visible change near the tap"
            d.text((600,970), f"Real time   /   {metric}   /   60 fps", font=small, fill=dim, anchor="mt")
            cache = {}
            for k in range(total):
                t = k/RATE-(.5 if rapid else PRE)
                frame = base.copy()
                pen = ImageDraw.Draw(frame)
                for n, (cap,left,color,name) in enumerate(zip(captures, (68,652), (blue,mint), ("Original","Updated"))):
                    event = cap.metrics[app]
                    i = windows[app,n][k] if rapid else bisect.bisect_right(cap.times,event["t"]+t)-1
                    visible = cap.times[i]-event["t"] if rapid else t
                    if n not in cache or cache[n][0] != i:
                        raw = Image.frombytes("RGB",(384,512),cap.frame(i))
                        cache[n] = (i,raw.resize((480,640),Image.Resampling.LANCZOS))
                    frame.paste(cache[n][1],(left,205))
                    pen.text((left,151), name, font=label, fill=color)
                    if screens and visible >= event["response"]-1e-8:
                        feedback = f'First change  {event["response"]*1000:.0f} ms'
                        pen.text((left+480,157), feedback, font=small, fill=pale, anchor="rt")
                    if 0 <= t < event["release"]-event["t"]:
                        x,y = left+round(event["x"]*1.25),205+round(event["y"]*1.25)
                        pen.ellipse((x-32,y-32,x+32,y+32),outline="#0695ff",width=4)
                    if screens and t >= 0:
                        moment = event["screen"]
                        message = f"Screen at {moment:.2f} s" if visible >= moment-1e-8 else f"{t:.2f} s"
                    elif t >= event["response"]:
                        message = f'{event["response"]*1000:.0f} ms'
                    elif t >= 0:
                        message = "Tap"
                    else:
                        message = "Ready"
                    pen.text((left+240,874), message, font=number, fill=color, anchor="mt")
                pen.rectangle((68,940,1132,944),fill="#283c54")
                pen.rectangle((68,940,68+int(1064*(k+1)/total),944),fill=mint)
                ff.stdin.write(frame.tobytes())
        ff.stdin.close()
        if ff.wait():
            raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, nargs="+")
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--phases", type=Path, help="Join first feedback to the matching private logs ZIP")
    parser.add_argument("--responses", type=Path, help="Export three real-time first launches from one tour")
    parser.add_argument("--holds", action="store_true", help="Measure identical content after icon feedback")
    parser.add_argument("--screens", action="store_true", help="Time matching stock app layouts")
    args = parser.parse_args()
    if args.holds:
        args.screens = True
    if args.responses:
        if args.compare or len(args.input) != 1:
            parser.error("--responses needs a single recording")
        args.screens = True
    captures = [Capture(path, allow_rapid=not args.responses) for path in args.input]
    if args.compare and any(c.rapid for c in captures):
        args.screens = True
    if args.phases:
        if len(captures) != 1:
            parser.error("--phases needs a single recording")
        if not args.holds:
            print("Feedback intervals", json.dumps(feedback_phases(captures[0], args.phases)))
    if args.screens:
        os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_LAUNCHER_CANVAS="1",
                          J72T_VM_APP_CANVAS="1", J72T_VM_CLOCK_CANVAS="1")
        for cap in captures:
            app_screens(cap)
            if args.holds and args.phases:
                print("Feedback intervals", json.dumps(feedback_phases(cap, args.phases, holds=True)))
            if args.holds:
                print(cap.path.name, "longest unchanged center ms", json.dumps({
                    app: round(longest_content_hold(cap, event, event["layout_index"])*1000, 2)
                    for app, event in cap.metrics.items()}))
            print(cap.path.name, "screen ms", {k:round(v["screen"]*1000,1) for k,v in cap.metrics.items()})
            print(cap.path.name, "longest preview gap ms and missed previews",
                  {k:(round(v["preview_gap"]*1000,1),v["screen_missed"]) for k,v in cap.metrics.items()})
    for path, cap in zip(args.input, captures):
        print(path.name, json.dumps({k: {"ms": round(v["response"]*1000, 2), "missed": v["missed"]}
                                    for k,v in cap.metrics.items()}), flush=True)
    if args.responses:
        response_video(captures[0], args.responses)
    if args.compare:
        if len(captures) != 2 or any(v["missed"] for c in captures for v in c.metrics.values()):
            parser.error("Need two captures with every preview recorded through feedback")
        render(captures, args.compare, screens=args.screens)
