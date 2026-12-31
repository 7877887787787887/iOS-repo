"""Measure overlapping SystemUI frames in the disposable J72t guest."""
import json
from pathlib import Path
import re
import runpy
import sys

reader = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
# Use guest monotonic time throughout. Never sum durations from overlapping frames.
phases = ("IntendedVsync", "Vsync", "PerformTraversalsStart", "DrawStart",
          "SyncQueued", "SyncStart", "IssueDrawCommandsStart", "SwapBuffers",
          "SwapBuffersCompleted", "FrameCompleted")


def ms(ns):
    return round(ns / 1e6, 3)


def coverage(intervals):
    total = end = 0
    for a, b in sorted(intervals):
        if not 0 < a <= b:
            raise ValueError("Reversed frame interval")
        total += max(0, b - max(a, end))
        end = max(end, b)
    return total


def last_window_times(message):
    # CanvasContext records the last native-window calls, not the total
    # time blocked inside eglSwapBuffers. A reported zero can be synthetic.
    fields = (b"DequeueBufferDuration", b"QueueBufferDuration")
    result = {}
    for label, key in zip(("dequeue", "queue"), fields, strict=True):
        values = re.findall(rb"(?:^|, )" + key + rb"=([^,]*)(?=,|$)", message)
        if (message.count(key + b"=") != 1 or len(values) != 1 or not values[0].isdigit()
                or len(values[0]) > 19 or int(values[0]) >= 1 << 63):
            return None
        result[label] = ms(int(values[0]))
    return result


def analyze(identity, entries):
    _, start, ui, _, _ = identity
    frames = []
    spans, swaps, traversals = [], [], []
    seen = set()
    incomplete = 0
    for _, pid, seq, level, message in sorted(set(entries), key=lambda row: row[2]):
        if pid != ui or seq <= start or not message.startswith(b"Davey!"):
            continue
        if seq in seen or level != 4:
            raise ValueError("Conflicting SystemUI frame record")
        seen.add(seq)
        values = re.findall(rb"(\w+)=(\d+)", message)
        row = {k.decode("ascii"): int(v) for k, v in values}
        if len(row) != len(values) or not all(name in row for name in phases):
            incomplete += 1
            continue
        t = [row[name] for name in phases]
        if not t[0] or t != sorted(t):
            incomplete += 1
            continue
        spans.append((t[0], t[-1]))
        swaps.append((t[7], t[8]))
        traversals.append((t[2], t[3]))
        gaps = {phases[i] + "_to_" + phases[i+1]: ms(b-a)
                for i, (a, b) in enumerate(zip(t, t[1:]))}
        frames.append(dict(seq=seq, intended_ms=ms(t[0]), finished_ms=ms(t[-1]),
                           interval_ms=ms(t[-1]-t[0]), phases_ms=gaps,
                           last_window_ms=last_window_times(message)))
    if not frames:
        raise ValueError("No complete SystemUI slow frame records")
    return dict(pid=ui, retained_frames=frames, incomplete=incomplete,
                covered_ms=ms(coverage(spans)), swap_ms=ms(coverage(swaps)),
                traversal_ms=ms(coverage(traversals)),
                concurrent_swap_traversal_ms=ms(coverage(swaps) + coverage(traversals)
                                                - coverage(swaps + traversals)))


def audit(ram):
    return analyze(reader["service"](ram), reader["entries"](ram, b"HWUI"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Usage: audit-h4-frames.py PRIVATE_H4_GUEST_DIR")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), indent=2))
