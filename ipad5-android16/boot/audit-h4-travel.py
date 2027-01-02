"""Check Settings travel per displayed tick in a 60 Hz VM recording."""
import argparse
import bisect
import json
import math
from pathlib import Path
import runpy
import statistics
import subprocess
import zipfile

HERE = Path(__file__).resolve().parent
drag = runpy.run_path(str(HERE / "audit-h4-drag.py"))
render = runpy.run_path(str(HERE / "render-h4-tour.py"))
FPS = 60


def steps(positions, expected):
    """Count stationary ticks and large jumps separately for linear test gestures."""
    if (not 0 < expected < 20 or len(positions) < 12
            or any(type(pos) is not int or pos < 0 for pos in positions)):
        raise ValueError("Invalid swipe window")
    diffs = [b - a for a, b in zip(positions, positions[1:])]
    if min(diffs) < 0:
        raise ValueError("List moved backwards")
    return dict(ticks=len(diffs), repeated=diffs.count(0),
                large=sum(d > 1.5 * expected for d in diffs),
                step_px=round(expected, 2), observed_px=diffs,
                mean_error_px=round(statistics.mean(abs(d-expected) for d in diffs), 3))


def decode(movie, wanted):
    """Use the center of the 768 x 1200 guided video without its two captions."""
    args = ["ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json",
            "-show_entries", "stream=width,height,avg_frame_rate:frame=best_effort_timestamp_time", movie]
    meta = json.loads(subprocess.check_output(args))
    stream, = meta["streams"]
    count = len(meta["frames"])
    if ((stream["width"], stream["height"], stream["avg_frame_rate"]) != (768, 1200, "60/1")
            or count != 900 or min(wanted) < 0 or max(wanted) >= count
            or any(not abs(float(f["best_effort_timestamp_time"])-i/FPS) < 1e-6
                   for i, f in enumerate(meta["frames"]))):
        raise ValueError("Expected 15-second 60 fps guided recording")
    cmd = ["ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "2", "-i", movie,
           "-map", "0:v:0", "-vf", "crop=768:1024:0:60,scale=384:512:flags=area",
           "-vsync", "0", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
    kept = {}
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            for tick in range(count):
                rgb = proc.stdout.read(drag["SIZE"])
                if len(rgb) != drag["SIZE"]:
                    raise ValueError("Short video")
                if tick in wanted:
                    kept[tick] = rgb
            if proc.stdout.read(1) or proc.wait():
                raise ValueError("Invalid video end")
        finally:
            proc.stdout.close()
    return kept


def window(points):
    t, x, y = points[0]
    end, _, dest = points[-1]
    if not .45 <= end-t <= .55 or x != 182 or (y, dest) not in ((397, 138), (130, 410)):
        raise ValueError("Expected linear Settings swipe")
    # Match the middle 100 to 380 ms window in the raw drag measurement.
    ticks = range(math.ceil((t+.1)*FPS), math.floor((t+.38)*FPS)+1)
    return math.floor((t-.05)*FPS), ticks, 1 if dest > y else -1, abs(dest-y)/(end-t)/FPS


def offsets(fetch, source, ticks, direction):
    def features(t):
        f = drag["features"](fetch(t))
        # Omit the contact marker and edges of its pooled bins.
        f[:, 8:11] = 0
        return f
    base = features(source)
    return [drag["locate"](base, features(t), direction)[0] for t in ticks]


def verify(raw, decoded):
    if not raw or len(raw) != len(decoded) or any(abs(a-b) > 1 for a, b in zip(raw, decoded)):
        raise ValueError("Encoded list position disagrees with recorded pixels")


def original_slots(frames):
    """Match the ordinary unbuffered export, including collisions.

    The encoder displays the most recent completed preview at each tick.
    Use the same floating point comparison as the encoder at tick boundaries.
    """
    if not frames or not 0 <= frames[0][0] <= 1/FPS:
        raise ValueError("Missing initial Home preview")
    slots = [0]
    for (before, seq), (t, current) in zip(frames, frames[1:]):
        if not before < t < 59 or not current > seq:
            raise ValueError("Invalid preview order")
        tick = math.floor(t * FPS)
        slots.append(tick + int(tick / FPS < t))
    return slots


def audit(logs, capture, movie=None, *, original=False):
    report = drag["audit"](logs, capture)
    with zipfile.ZipFile(logs) as archive:
        data = json.loads(archive.read("tour/tour.json"))
    if data.get("rapid") is not True or render["FPS"] != FPS:
        raise ValueError("Expected the rapid 60 Hz tour")
    windows = [window(pts) for label, pts, _ in data["events"] if label.startswith("Scroll ")]
    wanted = {tick for ref, ticks, _, _ in windows for tick in (ref, *ticks)}
    slots = (original_slots(data["frames"]) if original else
             render["home_slots"](data["frames"], data["guest_ns"]))
    members = {tick: f'tour/{data["frames"][bisect.bisect_right(slots, tick)-1][1]}.rgb'
               for tick in wanted}
    if capture.is_dir():
        raw = {}
        for name in set(members.values()):
            path = capture/name
            if path.is_symlink() or not path.is_file() or path.stat().st_size != drag["SIZE"]:
                raise ValueError("Invalid tracking frame")
            raw[name] = path.read_bytes()
    else:
        with zipfile.ZipFile(capture) as z:
            if any(z.getinfo(name).file_size != drag["SIZE"] for name in members.values()):
                raise ValueError("Invalid tracking frame in archive")
            raw = {name: z.read(name) for name in set(members.values())}
    decoded = decode(movie, wanted) if movie else None
    rows = {}
    for label, (ref, ticks, direction, expected) in zip(drag["spacing"]["KEYS"], windows, strict=True):
        positions = offsets(lambda tick: raw[members[tick]], ref, ticks, direction)
        rows[label] = steps(positions, expected)
        if decoded:
            verify(positions, offsets(decoded.__getitem__, ref, ticks, direction))
    return dict(trial=report["trial"], decoded=bool(decoded), swipes=rows,
                schedule="original" if original else "paced",
                collisions_15s=sum(a == b and a < 900 for a, b in zip(slots, slots[1:])),
                totals={k: sum(row[k] for row in rows.values()) for k in ("ticks", "repeated", "large")})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--video", type=Path)
    parser.add_argument("--original", action="store_true",
                        help="Audit the ordinary export without --paced, retaining real timing collisions")
    args = parser.parse_args()
    print(json.dumps(audit(args.logs, args.capture, args.video, original=args.original), indent=2))
