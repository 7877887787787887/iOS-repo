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


def markers(events):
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
            out += (f"Dialogue: 0,{stamp(t)},{stamp(end)},Touch,,0,0,0,,"
                    + r"{\an7\pos(" + f"{2*x-17},{2*y-17})" + fade + r"\p1}" + shape + "\n")
    return out


def render(folder, output, clean):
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
            (Path(tmp) / "touch.ass").write_text(markers(data["events"]))
            filters += ",ass=touch.ass"
        args = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "384x512", "-r", str(FPS), "-i", "-", "-an", "-vf", filters, "-c:v", "libx264",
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
    args = parser.parse_args()
    render(args.folder, args.output, args.clean)
