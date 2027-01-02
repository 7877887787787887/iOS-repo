"""Estimate Settings list displacement from the J72t VM's unmarked previews.

Run on the ARM64 capture host with NumPy. Input and preview timing both use
the recorder clock. This is a tracking estimate, not a physical latency test.
"""
import argparse
import bisect
import json
import math
from pathlib import Path
import runpy
import statistics
import zipfile

spacing = runpy.run_path(str(Path(__file__).with_name("replay-h4-spacing.py")))
SIZE = 384 * 512 * 3


def features(rgb):
    import numpy as np
    if len(rgb) != SIZE:
        raise ValueError("Invalid preview length")
    # Drop the fixed header, taskbar and scroll thumb. Retain horizontal
    # structure so similar text baselines in adjacent rows are distinct.
    g = np.frombuffer(rgb, dtype=np.uint8).reshape(512, 384, 3)[105:430, 30:335, 1]
    return np.abs(np.diff(g.astype(np.float64), axis=1)).reshape(325, 19, 16).sum(axis=2)


def locate(reference, current, direction):
    """Match against the pre-contact frame so offsets never accumulate drift."""
    import numpy as np
    if direction not in (-1, 1):
        raise ValueError("Invalid direction")
    a, b = (reference, current) if direction == -1 else (current, reference)
    # For displacement k, compare a[k:] to b[:-k] over the same area.
    # Restrict the search to 230 rows so at least 95 rows still overlap.
    dots = sum(np.correlate(y, x, mode="full")[324:555] for x, y in zip(b.T, a.T, strict=True))

    def energy(x):
        return np.cumsum(np.sum(x*x, axis=1))[::-1][:len(dots)]

    norm = np.sqrt(energy(a[::-1])*energy(b))
    scores = np.divide(dots, norm, out=np.zeros_like(dots), where=norm > 0)
    offset = int(scores.argmax())
    rival = scores[np.abs(np.arange(len(scores))-offset) > 2].max()
    if scores[offset] < .86 or scores[offset]-rival < .055 or offset == len(scores)-1:
        raise ValueError("Uncertain list alignment")
    return offset, float(scores[offset])


def drag(points, samples, baseline):
    """Convert each observed displacement back to time along the supplied gesture."""
    t0, _, y0 = points[0]
    direction = 1 if points[-1][2] > y0 else -1
    distances = [(y-y0)*direction for _, _, y in points]
    if (not all(a < b for a, b in zip(distances, distances[1:]))
            or not all(a[0] < b[0] for a, b in zip(points, points[1:]))):
        raise ValueError("Input must advance monotonically")
    estimate = []
    initial = None
    previous = -1
    floor = 1.
    reference = features(baseline)
    for stamp, rgb in samples:
        elapsed = stamp - t0
        # Use the same middle portion for both gestures. This excludes
        # fling, the end stop and the changing overlap near the viewport edge.
        if not 0 <= elapsed <= .380:
            raise ValueError("Sample outside contact window")
        offset, quality = locate(reference, features(rgb), direction)
        if offset < previous:
            raise ValueError("List moved backwards")
        previous = offset
        floor = min(floor, quality)
        if initial is None and offset:
            initial = elapsed
        if elapsed < .100:
            continue
        i = bisect.bisect_left(distances, offset)
        if i == 0 or i == len(distances):
            raise ValueError("Motion outside input path")
        fraction = (offset-distances[i-1])/(distances[i]-distances[i-1])
        crossing = points[i-1][0] + fraction*(points[i][0]-points[i-1][0])
        if crossing > stamp:
            raise ValueError("Preview leads input")
        estimate.append((stamp-crossing)*1000)
    if initial is None or len(estimate) < 8:
        raise ValueError("Insufficient movement")
    return dict(first_motion_ms=round(1000*initial, 2), count=len(estimate),
                median_ms=round(statistics.median(estimate), 2),
                p95_ms=round(sorted(estimate)[math.ceil(.95*len(estimate))-1], 2),
                min_correlation=round(floor, 4))


def audit(logs, capture):
    # Require the full scroll route and validate DRM and composer evidence
    # before reading any pixels. Accept live capture folders or ZIP archives.
    check = spacing["replay"](logs)
    with zipfile.ZipFile(logs) as z:
        data = json.loads(z.read("tour/tour.json"))
    spacing["tour"]["timings"](data, stock_drawer=True, settings_x=118)
    if capture.is_dir():
        def read(name):
            p = capture/"tour"/name
            if p.is_symlink() or not p.is_file() or p.stat().st_size > SIZE:
                raise ValueError("Invalid capture member")
            return p.read_bytes()
        return measure(check, data, read)
    with zipfile.ZipFile(capture) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate capture member")

        def read(name):
            item = z.getinfo("tour/"+name)
            if item.file_size > SIZE:
                raise ValueError("Oversized capture member")
            return z.read(item)
        return measure(check, data, read)


def delivery(data):
    """Host move deadlines and QMP replies. Neither proves Android consumption."""
    route = spacing["tour"]["recorder"]["rapid_route"]()[2:8]
    replies = data.get("move_ack")
    packed = data.get("packed_swipe_frames")
    if (data.get("rapid") is not True or len(data["events"]) != 13
            or ("move_ack" in data) != ("packed_swipe_frames" in data)
            or (replies is not None and (len(replies) != 6 or type(packed) is not int
                        or not 1 <= packed <= 256))
            or ("move_ack" in data and replies is None)):
        raise ValueError("Expected six complete rapid swipe records")
    delays, intervals, roundtrips = [], [], []
    for j, ((label, pts, end), (name, x, y, to, hold, _)) in enumerate(
            zip(data["events"][2:8], route, strict=True)):
        if (name != label or len(pts) != round(hold*120)
                or (replies is not None and len(replies[j]) != len(pts)-1)):
            raise ValueError("Incomplete move record")
        period = hold/len(pts)
        for i in range(1, len(pts)):
            t = pts[i][0]
            if not pts[i-1][0] < t < end:
                raise ValueError("Out-of-order move")
            delays.append(abs((t-pts[0][0]) - period*i))
            intervals.append(t-pts[i-1][0])
            if replies is not None:
                ack = replies[j][i-1]
                if not t <= ack <= (pts[i+1][0] if i+1 < len(pts) else end):
                    raise ValueError("Invalid QMP acknowledgement")
                roundtrips.append(ack-t)

    def stats(values):
        return dict(median_ms=round(statistics.median(values)*1000, 3),
                    p95_ms=round(sorted(values)[math.ceil(.95*len(values))-1]*1000, 3),
                    max_ms=round(max(values)*1000, 3))
    return dict(moves=len(delays), host_deadline_error=stats(delays), interval=stats(intervals),
                over_12ms=sum(dt > .012 for dt in intervals), packed_frames=packed,
                qmp=stats(roundtrips) if roundtrips else None)


def measure(check, data, read):
    if json.loads(read("tour.json")) != data:
        raise ValueError("Capture does not match logs")
    moves = [pts for label, pts, _ in data["events"] if label.startswith("Scroll ")]
    results = {}
    for key, points in zip(spacing["KEYS"], moves, strict=True):
        start = points[0][0]
        before = [seq for t, seq in data["frames"] if t < start]
        region = [(t, seq) for t, seq in data["frames"] if start <= t <= start+.380]
        if (not before or not region or region[0][1] != before[-1]+2
                or any(b[1] != a[1]+2 for a, b in zip(region, region[1:]))):
            raise ValueError("Lost preview in tracking window")
        samples = ((t, read(f"{seq}.rgb")) for t, seq in region)
        results[key] = drag(points, samples, read(f"{before[-1]}.rgb"))
    return dict(delivery=delivery(data) if data.get("rapid") else None,
                archive=check["archive"], trial=check["trial"], swipes=results,
                median_swipe_ms=round(statistics.median(r["median_ms"] for r in results.values()), 2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path)
    parser.add_argument("capture", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.logs, args.capture), indent=2))
