"""Encode an H4 tour at wall-clock speed, optionally showing recorded touches."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import tempfile

FPS = 30
WIDTH, HEIGHT = 384, 512


def stamp(seconds):
    t = round(seconds * 100)
    return f"0:00:{t // 100:02d}.{t % 100:02d}"


def markers(events, trails=False):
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
            end = up + .32 if final else points[i+1][0]
            fade = r"\fad(0,260)" if final else ""
            if not (0 <= x < WIDTH and 0 <= y < HEIGHT and 0 <= t <= end < 60):
                raise ValueError("Unexpected tour input")
            if trails and i:
                # Connect only recorded positions, fading each segment separately.
                # A tap has no previous point. Never draw ahead of an input.
                _, prev_x, prev_y = points[i-1]
                path = f"m {2*prev_x} {2*prev_y} l {2*x} {2*y}"
                out += (f"Dialogue: 0,{stamp(t)},{stamp(t+.24)},Touch,,0,0,0,,"
                        + r"{\an7\pos(0,0)\bord4\shad0\3c&HFF8037&\3a&H30&\fad(0,240)\p1}"
                        + path + "\n")
            out += (f"Dialogue: 1,{stamp(t)},{stamp(end)},Touch,,0,0,0,,"
                    + r"{\an7\pos(" + f"{2*x-17},{2*y-17})" + fade + r"\p1}" + shape + "\n")
    return out


def timeline(events, duration):
    actions = ["Apps", "Settings", "Scroll down", "Scroll up", "Home", "Files", "Home", "Clock", "Home"]
    if [e[0] for e in events] != actions:
        raise ValueError("Expected the nine recorded H4 gestures")
    starts = [0.0] + [e[1][0][0] - .35 for e in events] + [duration]
    if not all(0 <= a < b < 59 for a, b in zip(starts, starts[1:])):
        raise ValueError("Unexpected gesture timing")
    captions = ["Tablet home screen", "Swipe up for apps", "Open Settings", "Scroll down",
                "Scroll back up", "Return home", "Open Files", "Return home", "Open Clock", "Return home"]
    return starts, captions


def chapters(events, duration):
    starts, captions = timeline(events, duration)
    ticks = [round(t * 100) for t in starts]
    result = ";FFMETADATA1\n"
    for label, a, b in zip(captions, ticks[:-1], ticks[1:], strict=True):
        if b <= a:
            raise ValueError("Chapter shorter than the caption time base")
        result += f"[CHAPTER]\nTIMEBASE=1/100\nSTART={a}\nEND={b}\ntitle={label}\n"
    return result


def guide(events, duration):
    starts, captions = timeline(events, duration)
    result = markers([]).replace("PlayResY: 1024", "PlayResY: 1200")

    def cue(a, b, style, text):
        return f"Dialogue: 0,{stamp(a)},{stamp(b)},Touch,,0,0,0,,{{\\bord0\\shad0\\alpha&H00&{style}}}{text}\n"

    result += cue(0, duration, r"\pos(30,14)\b1\fs29\c&HF3F5F7&", "Android 16")
    result += cue(0, duration, r"\an9\pos(738,16)\fs24\c&HE1DBCB&", "J72t VM    /    Real time")
    for i, (label, a, b) in enumerate(zip(captions, starts, starts[1:])):
        result += cue(a, b, r"\pos(30,1111)\b1\fs43\c&HFFFFFF&", label)
        count = "HOME" if not i else f"{i:02d}  /  09"
        result += cue(a, b, r"\an9\pos(738,1120)\b1\fs26\c&HE1E77D&", count)
    for i in range(10):
        x = 30 + 71 * i
        shape = f"m {x} 1170 l {x+65} 1170 {x+65} 1175 {x} 1175"
        if i:
            result += cue(0, starts[i], r"\pos(0,0)\p1\c&H544236&", shape)
        result += cue(starts[i], duration, r"\pos(0,0)\p1\c&HE1E77D&", shape)
    return result


def render(folder, output, clean, guided=False):
    data = json.loads((folder / "tour.json").read_text())
    frames = data["frames"]
    duration = data["duration"]
    if not (2 <= len(frames) <= 1600 and 0 < duration < 59 and
            all(0 <= t <= duration and type(seq) is int and seq > 0 for t, seq in frames) and
            all(a[0] < b[0] and a[1] < b[1] for a, b in zip(frames, frames[1:]))):
        raise ValueError("Expected a monotonic preview recording")
    with tempfile.TemporaryDirectory() as tmp:
        filters = "scale=768:1024:flags=lanczos"
        if not clean:
            (Path(tmp) / "touch.ass").write_text(markers(data["events"], trails=guided))
            filters += ",ass=touch.ass"
        metadata = []
        if guided:
            (Path(tmp) / "chapters.txt").write_text(chapters(data["events"], duration))
            metadata = ["-f", "ffmetadata", "-i", "chapters.txt", "-map", "0:v:0", "-map_chapters", "1"]
            (Path(tmp) / "guide.ass").write_text(guide(data["events"], duration))
            filters += ",pad=768:1200:0:60:0x101B2B,ass=guide.ass"
        args = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "384x512", "-r", str(FPS), "-i", "-", *metadata, "-an", "-vf", filters, "-c:v", "libx264",
                "-threads", "3", "-pix_fmt", "yuv420p", "-preset", "veryfast", "-crf", "15",
                "-movflags", "+faststart", "-metadata", "title=J72t Android 16 | VM navigation", output.absolute()]
        with subprocess.Popen(args, cwd=tmp, stdin=subprocess.PIPE) as process:
            index = 0
            loaded = None
            for n in range(math.ceil(duration * FPS)):
                while index + 1 < len(frames) and frames[index + 1][0] <= n / FPS:
                    index += 1
                seq = frames[index][1]
                if seq != loaded:
                    image = (folder / f"{seq}.rgb").read_bytes()
                    if len(image) != WIDTH * HEIGHT * 3:
                        raise ValueError("Incomplete frame")
                    loaded = seq
                process.stdin.write(image)
            process.stdin.close()
            if process.wait():
                raise RuntimeError("Tour encoding failed")
    print(f"Encoded {duration:.2f}s from {len(frames)} preview updates")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--guided", action="store_true", help="Caption each gesture outside the screen")
    args = parser.parse_args()
    render(args.folder, args.output, args.clean, args.guided)
