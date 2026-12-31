"""Correlate retained SystemUI SW Vulkan calls with HWUI on the monotonic clock."""
from pathlib import Path
import json
import math
import re
import runpy
import sys

frames = runpy.run_path(str(Path(__file__).with_name("audit-h4-frames.py")))
reader = frames["reader"]
LABELS = ("opt", "jit", "execute", "idle", "release", "pipeline", "fence", "sync",
          "draw", "pixel", "vertex", "setup", "acquire", "submit")
SPAN = re.compile(rb"([a-z]+) (\d{1,12}) (\d{1,12}) (\d{1,12})")
STARTUP_US = 30_000_000


def analyze(identity, hwui, gpu):
    _, start, pid, _, _ = identity
    rows = set(hwui)
    report = frames["analyze"](identity, rows)
    candidates = [f for f in report["retained_frames"] if f["intended_ms"] < STARTUP_US / 1000]
    if not candidates:
        raise ValueError("No SystemUI startup frame")
    swap = max(candidates, key=lambda f: f["phases_ms"]["SwapBuffers_to_SwapBuffersCompleted"])
    seq = swap["seq"]
    (uid, message), = {(u, msg) for u, p, n, _, msg in rows if p == pid and n == seq}
    if not 10000 <= uid < 20000:
        raise ValueError("Expected a SystemUI app UID")
    fields = dict(re.findall(rb"(\w+)=(\d+)", message))
    lo, hi = (int(fields[k]) // 1000 for k in (b"SwapBuffers", b"SwapBuffersCompleted"))
    if not 0 < lo < hi <= 60_000_000:
        raise ValueError("Invalid startup swap clock")
    seen = set()
    spans = []
    damaged = 0
    for owner, proc, n, level, text in set(gpu):
        if (proc != pid or owner != uid or level != 4 or n <= start or n in seen or n == seq):
            raise ValueError("Unexpected SystemUI timing writer or sequence")
        seen.add(n)
        match = SPAN.fullmatch(text)
        if not match:
            damaged += 1
            continue
        label = match[1].decode("ascii")
        a, b, used = map(int, match.groups()[1:])
        if label not in LABELS or not 0 < a < b or not 8000 <= b-a <= 120_000_000 or used > b-a+1000:
            raise ValueError("Invalid SystemUI call interval")
        if a < hi and b > lo:
            spans.append((label, a, b, used))
    if not spans:
        raise ValueError("No driver call overlapping the startup swap")

    def coverage(labels):
        items = [(max(a, lo), min(b, hi)) for name, a, b, _ in spans if name in labels]
        return frames["coverage"](items)

    calls = {}
    for label in LABELS:
        subset = [(a, b, cpu) for name, a, b, cpu in spans if name == label]
        if not subset:
            continue
        inside = [cpu for a, b, cpu in subset if lo <= a and b <= hi]
        calls[label] = dict(overlap_us=coverage([label]), count=len(subset),
                            contained=len(inside), contained_thread_cpu_us=sum(inside))
    return dict(frame_seq=seq, start_us=lo, end_us=hi, swap_us=hi-lo,
                observed_us=coverage(LABELS), compiler_us=coverage(("opt", "jit")),
                damaged_records=damaged, incomplete_frames=report["incomplete"],
                last_window_ms=swap["last_window_ms"], calls=calls)


def validate(data):
    fields = {"frame_seq", "start_us", "end_us", "swap_us", "observed_us",
              "compiler_us", "damaged_records", "incomplete_frames"}
    if (not isinstance(data, dict) or set(data) != fields | {"calls", "last_window_ms"}
            or any(type(data[k]) is not int or data[k] < 0 for k in fields)
            or not 0 < data["frame_seq"] < 1 << 48
            or not 0 < data["start_us"] < data["end_us"] <= 60_000_000
            or data["swap_us"] != data["end_us"] - data["start_us"]
            or not 0 < data["observed_us"] <= data["swap_us"]):
        raise ValueError("Invalid SystemUI swap record")
    window = data["last_window_ms"]
    if window is not None and (not isinstance(window, dict) or set(window) != {"queue", "dequeue"}
                               or any(type(v) not in (float, int) or not 0 <= v < 1e13
                                      or not math.isfinite(v) for v in window.values())):
        raise ValueError("Invalid last native-window measurements")
    calls = data["calls"]
    if not isinstance(calls, dict) or not calls or not set(calls).issubset(LABELS):
        raise ValueError("Missing or unknown driver call")
    for row in calls.values():
        if (not isinstance(row, dict) or set(row) != {"count", "contained", "overlap_us", "contained_thread_cpu_us"}
                or any(type(v) is not int or v < 0 for v in row.values())
                or not 0 < row["overlap_us"] <= data["observed_us"]
                or not 0 < row["count"] or row["contained"] > row["count"]
                or row["contained_thread_cpu_us"] > row["contained"] * (row["overlap_us"] + 1000)):
            raise ValueError("Invalid driver call summary")
    for key, names in (("observed_us", LABELS), ("compiler_us", ("jit", "opt"))):
        spans = [calls[name]["overlap_us"] for name in names if name in calls]
        if not max(spans, default=0) <= data[key] <= min(data["observed_us"], sum(spans)):
            raise ValueError("Invalid interval union")
    return data


def audit(mem, identity=None):
    if identity is None:
        identity = reader["service"](mem)
    return analyze(identity, reader["entries"](mem, b"HWUI"), reader["entries"](mem, b"J72UiGpu"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected a private H4 timing guest directory")
    print(json.dumps(reader["inspect"](Path(sys.argv[1]), audit), sort_keys=True))
