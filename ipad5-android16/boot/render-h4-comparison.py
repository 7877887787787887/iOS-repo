"""Compare two VM tours at their original speed, with independent input traces."""
import json
import math
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile


HERE = Path(__file__).resolve().parent
video = runpy.run_path(str(HERE / "render-h4-tour.py"))
timings = runpy.run_path(str(HERE / "audit-h4-tour.py"))["timings"]
FPS = video["FPS"]


def compare(first, second):
    a, b = timings(first), timings(second)
    if len(a) != len(b) or any(abs(t - u) > .05 for t, u in zip(a, b)):
        raise ValueError("Gesture timelines differ by more than 50 ms")
    return max(first["duration"], second["duration"])


def samples(path, capture, count):
    frames = iter(capture["frames"])
    item = next(frames, None)
    current = bytes(384 * 512 * 3)
    for n in range(count):
        while item and item[0] <= n / FPS:
            source = path / f"{item[1]}.rgb"
            if source.is_symlink() or source.stat().st_size != 384 * 512 * 3:
                raise ValueError("Unexpected preview")
            current = source.read_bytes()
            item = next(frames, None)
        yield current


def labels(events, duration):
    stamp = video["stamp"]
    result = video["markers"]([]).replace("PlayResX: 768", "PlayResX: 1280").replace(
        "PlayResY: 1024", "PlayResY: 960")
    def cue(x, y, size, color, text, start=0., end=duration, anchor=7):
        return (f"Dialogue: 0,{stamp(start)},{stamp(end)},Touch,,0,0,0,,"
                + rf"{{\an{anchor}\pos({x},{y})\fs{size}\c&H{color}&\alpha&H00&\bord0\shad0\b1}}"
                + text + "\n")
    result += cue(48, 12, 23, "E1DBCB", "ANDROID 16    /    J72t VM")
    result += cue(1232, 12, 23, "E1DBCB", "Real time    /    Blue marks show input", anchor=9)
    result += cue(48, 48, 42, "F5F8FB", "Threaded OpenGL")
    result += cue(656, 48, 42, "DCE981", "Inline OpenGL")
    starts, captions = video["timeline"](events, duration)
    for i, label in enumerate(captions):
        result += cue(48, 897, 36, "F5F8FB", label, starts[i], starts[i+1])
        result += cue(1232, 901, 29, "DCE981", f"{i+1:02d}   /   {len(captions):02d}",
                      starts[i], starts[i+1], 9)
    return result


def render(left, right, output):
    captures = [json.loads((p / "tour.json").read_text()) for p in (left, right)]
    duration = compare(*captures)
    count = math.ceil(duration * FPS)
    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        for index, capture in enumerate(captures):
            (tmp / f"{index}.ass").write_text(video["markers"](capture["events"], trails=True))
        events = captures[0]["events"]
        (tmp / "guide.ass").write_text(labels(events, duration))
        (tmp / "chapters.txt").write_text(video["chapters"](events, duration))
        # One pair of consecutive RGB frames enters the filter per display tick.
        filters = ("split[a][b];[a]crop=384:512:0:0,scale=576:768:flags=lanczos,ass=0.ass,"
                   "pad=608:768:0:0:0x101B2B[l];[b]crop=384:512:0:512,"
                   "scale=576:768:flags=lanczos,ass=1.ass[r];"
                   "[l][r]hstack,pad=1280:960:48:108:0x101B2B,ass=guide.ass")
        args = ["ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "rgb24",
                "-s", "384x1024", "-r", str(FPS), "-i", "-", "-f", "ffmetadata", "-i", "chapters.txt",
                "-map", "0:v:0", "-map_chapters", "1", "-an", "-filter_threads", "2", "-vf", filters,
                "-c:v", "libx264", "-threads", "3", "-pix_fmt", "yuv420p", "-preset", "veryfast",
                "-crf", "15", "-movflags", "+faststart", output.absolute()]
        with subprocess.Popen(args, cwd=tmp, stdin=subprocess.PIPE) as ff:
            for a, b in zip(samples(left, captures[0], count), samples(right, captures[1], count),
                            strict=True):
                ff.stdin.write(a)
                ff.stdin.write(b)
            ff.stdin.close()
            if ff.wait():
                raise RuntimeError("Comparison encode failed")
    print(f"Encoded {count} frames over {duration:.3f} seconds")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("Expected THREADED_TOUR INLINE_TOUR NEW_MP4")
    render(*(Path(s) for s in sys.argv[1:]))
