"""Explain virtual short-track latency, including failed trials. Never certifies a run."""
import ast
import json
from pathlib import Path
import runpy
import sys

pcm = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))


def samples(log, name):
    prefix = "VM PCM " + name + " "
    rows = [line[len(prefix):] for line in log.splitlines() if line.startswith(prefix)]
    if len(rows) != 1 or len(rows[0]) > 65536 or not rows[0].startswith("[("):
        raise ValueError("Expected one bounded list of " + name)
    result = ast.literal_eval(rows[0])
    if not isinstance(result, list) or not all(isinstance(row, tuple) for row in result):
        raise ValueError("Expected tuples in " + name)
    return result


def diagnose(log):
    clocks = samples(log, "clock records")
    repeats = samples(log, "repeat records")
    events = samples(log, "presentation samples")
    records = pcm["presentation_records"](events, clocks, repeats)
    drivers = samples(log, "driver records")
    marks = sorted(samples(log, "stereo records"))
    pid, = {row[0] for row in marks}
    if type(pid) is not int or pid <= 0:
        raise ValueError("Invalid PCM service")
    tracks = []
    for i, (row, end) in enumerate(zip(records, clocks + sorted(repeats), strict=True)):
        n = (24000, 48000, 96000)[i]
        request, complete = row["request_ms"], row["complete_ms"]
        expected = f"request={request} complete={complete}"
        if i:
            expected += f" frames={n} rate=48000 channels=2"
        if end[4] != expected.encode() or row["frames"] != n or row["presented"] != n:
            raise ValueError("Inconsistent short-track clocks")
        track = pcm["match_stream"](drivers, pid, request, complete)
        if i:
            track["frames"] = n
        tracks.append(track)
    markers = [list(row[1:]) for row in marks]
    first, extra = tracks[0], tracks[1:]
    pcm["stereo"](first, extra, markers)
    errors = []
    for fn, args in (("series", (first, extra)), ("presentation", (first, extra, markers, records))):
        try:
            pcm[fn](*args)
        except ValueError as exc:
            errors.append(str(exc))
    results = []
    for row, track, marker in zip(records, tracks, markers, strict=True):
        n = row["frames"]
        elapsed = row["complete_ms"] - row["request_ms"]
        offset = track["start_ms"] - row["request_ms"]
        # Each marker ends 32 frames after its first frame. The first begins
        # at 1/8 of the track. Infer the track start on the 48 kHz sample clock.
        start = offset + (marker[3] - 32 - n // 8) / 48
        lag = elapsed - row["age_ms"] - (start + n / 48)
        results.append(dict(frames=n, elapsed_ms=elapsed, driver_start_offset_ms=offset,
                            estimated_first_frame_ms=round(start, 3),
                            presentation_minus_estimated_tail_ms=round(lag, 3),
                            head_to_confirmation_ms=row["complete_ms"] - row["head_ms"]))
    return dict(scope="short track diagnostics only", timing_errors=errors, tracks=results)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Expected a guest log with short-track stereo markers")
    report = diagnose(Path(sys.argv[1]).read_text())
    print(json.dumps(report, indent=2))
    if report["timing_errors"]:
        sys.exit(1)
