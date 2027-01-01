"""Show the six measured Settings gestures in real time, trimming only idle periods."""
import argparse
import bisect
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
video = runpy.run_path(str(HERE / "render-h4-tour.py"))
FPS = video["FPS"]
LENGTH = 2  # seconds per gesture including lead-in and settling
KEYS = ("down", "up", "down2", "up2", "down3", "up3")


def indices(stamps, start):
    return [bisect.bisect_right(stamps, start + frame/FPS) - 1
            for frame in range(LENGTH * FPS)]


def align(data, results, clips, require_all=False):
    # The virtual panel and encoder clocks have independent phases. Only shift
    # the idle trim. Never retime events or change the duration of a frame.
    stamps, seqs = zip(*data["frames"], strict=True)
    output, counts = [], []
    for key, (base, *info) in zip(KEYS, clips, strict=True):
        row = results[key]["drm"]
        motion = {i for i, seq in enumerate(seqs)
                  if row["first_sequence"] <= seq <= row["last_sequence"]}
        best = None
        for tick in range(-60, 60):
            start = base + tick/(120*FPS)
            if (start < 0 or start + LENGTH > data["duration"]
                    or (output and start < output[-1][0] + LENGTH)):
                continue
            samples = indices(stamps, start)
            if samples[0] < 0 or start > stamps[min(motion)] or samples[-1] < max(motion):
                continue
            score = (len(motion.difference(samples)), abs(tick), start)
            if best is None or score < best:
                best = score
        if best is None or (require_all and best[0]):
            raise ValueError(f"Cannot cover the full {key} gesture at {FPS} FPS")
        lost, _, start = best
        output.append((start, *info))
        counts.append((len(motion) - lost, len(motion)))
    return output, counts


def segments(data, results):
    if data.get("scroll_pairs") != 3 or any(r["black_frames"] for r in results.values()):
        raise ValueError("Expected three scroll pairs without black frames")
    rows = [(label, points[0][0], up) for label, points, up in data["events"] if label.startswith("Scroll ")]
    clips = []
    for key, (label, stamp, up) in zip(KEYS, rows, strict=True):
        r = results[key]
        start = stamp - .55
        end = start + LENGTH
        a, b = r["drm"]["first_sequence"], r["drm"]["last_sequence"]
        times = [t for t, seq in data["frames"] if a <= seq <= b]
        if (label != ("Scroll down" if key.startswith("down") else "Scroll up")
                or r["missed_captures"] or not times or r["changes"] < 3
                or not 0 <= start < stamp < up < end <= data["duration"]
                or not stamp <= times[0] < times[-1] <= end - 1/FPS
                or (clips and clips[-1][0] + LENGTH > start)):
            raise ValueError("Incomplete or overlapping swipe")
        clips.append((start, label, r["guest_changes_per_s"], r["max_gap_without_capture_loss_ms"]))
    return clips


def captions(clips):
    stamp = video["stamp"]
    lines = [video["markers"]([]).replace("PlayResY: 1024", "PlayResY: 1280")]
    for i, (_, label, rate, gap) in enumerate(clips):
        a, b = stamp(i * LENGTH), stamp((i + 1) * LENGTH)

        def cue(style, text):
            lines.append(f"Dialogue: 0,{a},{b},Touch,,0,0,0,,{{\\bord0\\shad0\\alpha&H00&{style}}}{text}\n")

        cue(r"\pos(30,19)\b1\fs35\c&HF3F5F7&", "Android 16   /   Settings")
        cue(r"\an9\pos(738,25)\fs25\c&HE1DBCB&", "J72t VM    /    Real time")
        cue(r"\pos(30,1127)\fs26\c&HE1DBCB&", f"PASS   {1+i//2}  /  3")
        cue(r"\pos(30,1161)\fs46\b1\c&HFFFFFF&", label)
        cue(r"\an9\pos(738,1120)\fs56\b1\c&HDDEB7F&", f"{rate:.2f} FPS")
        cue(r"\an9\pos(738,1192)\fs25\c&HE1DBCB&", f"Longest gap   {gap:.1f} ms")
        for k in range(6):
            x = 30 + 119*k
            color = "DDEB7F" if k <= i else "544236"
            cue(r"\pos(0,0)\p1\c&H" + color + "&", f"m {x} 1250 l {x+112} 1250 {x+112} 1256 {x} 1256")
    return "".join(lines)


def encode(folder, output, require_all=False):
    audit = runpy.run_path(str(HERE / "audit-h4-tour.py"))
    results = audit["audit"](folder)
    data = json.loads((folder / "tour.json").read_text())
    clips, coverage = align(data, results, segments(data, results), require_all)
    for key, (used, total) in zip(KEYS, coverage, strict=True):
        print(key, f"{used}/{total} captured frames scheduled")
    stamps, seqs = zip(*data["frames"], strict=True)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "rates.ass").write_text(captions(clips))
        args = ["ffmpeg", "-v", "error", "-nostdin", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "384x512", "-r", str(FPS), "-i", "-", "-an", "-vf",
                "scale=768:1024:flags=lanczos,pad=768:1280:0:80:0x101B2B,ass=rates.ass",
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-threads", "3", "-preset", "veryfast",
                "-crf", "15", "-movflags", "+faststart", "-metadata", "title=J72t VM | Settings scroll test",
                output.absolute()]
        with subprocess.Popen(args, cwd=tmp, stdin=subprocess.PIPE) as ff:
            last = None
            for start, *_ in clips:
                for index in indices(stamps, start):
                    if index < 0:
                        raise ValueError("Missing lead-in")
                    if last != index:
                        pixels = (folder / f"{seqs[index]}.rgb").read_bytes()
                        if len(pixels) != audit["size"]:
                            raise ValueError("Incomplete preview")
                        last = index
                    ff.stdin.write(pixels)
            ff.stdin.close()
            if ff.wait():
                raise RuntimeError("Video encoding failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--home-composer", action="store_true")
    parser.add_argument("--require-all", action="store_true",
                        help="Fail if the 60 FPS export would skip any measured panel sample")
    args = parser.parse_args()
    for var in list(os.environ):
        if var.startswith("J72T_VM_"):
            del os.environ[var]
    for name in ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "PANEL_TIMING", "CLOCK_CANVAS"):
        os.environ["J72T_VM_"+name] = "1"
    if args.home_composer:
        os.environ["J72T_VM_HOME_COMPOSER"] = "1"
    encode(args.folder, args.output, args.require_all)
