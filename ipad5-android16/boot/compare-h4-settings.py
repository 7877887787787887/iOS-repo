"""Compare settled VM Settings previews before each gesture, with both bars excluded."""
import argparse
import bisect
import json
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent


def body(rgb):
    if len(rgb) != 384*512*3:
        raise ValueError("Unexpected preview dimensions")
    # Crop away the 48px status bar and 234px taskbar on the 1:4 preview.
    return rgb[12*384*3:453*384*3]


def screens(path):
    source = runpy.run_path(str(HERE / "compare-h4-taps.py"))["Capture"]
    capture = source(path, allow_rapid=True)
    try:
        data = json.loads(capture.read("tour.json"))
        if not capture.rapid or data["scroll_pairs"] != 3:
            raise ValueError("Expected six rapid Settings swipes")
        samples = []
        start = next(i for i, e in enumerate(data["events"]) if e[0] == "Scroll down")
        events = data["events"][start:start+7]
        if [v[0] for v in events] != ["Scroll down", "Scroll up"]*3+["Home"]:
            raise ValueError("Incomplete Settings route")
        for _, points, _ in events:
            i = bisect.bisect_left(capture.times, points[0][0])-1
            if i < 0:
                raise ValueError("Missing prior screen")
            samples.append(body(capture.frame(i)))
        if len(set(samples)) < 2:
            raise ValueError("No Settings motion")
        return samples
    finally:
        if capture.archive:
            capture.archive.close()


def compare(before, after):
    if len(before) != 7 or len(after) != 7:
        raise ValueError("Incomplete comparison")
    report = []
    for a,b in zip(before, after, strict=True):
        if len(a) != len(b) or len(a) != 441*384*3:
            raise ValueError("Unexpected body dimensions")
        if a == b:
            report.append(dict(changed_pixels=0, peak_channel_delta=0))
            continue
        diff = [abs(x-y) for x,y in zip(a, b, strict=True)]
        pixels = [i//3 for i in range(0, len(diff), 3) if any(diff[i:i+3])]
        xs = [i % 384 for i in pixels]
        report.append(dict(changed_pixels=len(pixels), peak_channel_delta=max(diff),
                           bounds=[min(xs), 12+pixels[0]//384, max(xs), 12+pixels[-1]//384]))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("captures", type=Path, nargs="+")
    args = parser.parse_args()
    reference = screens(args.reference)
    for path in args.captures:
        print(json.dumps(dict(capture=path.name, screens=compare(reference, screens(path)))))
