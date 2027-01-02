"""Read only Android 16 FrameTimeline timing fields between private H4 VM swipes."""
from pathlib import Path
import runpy
import struct
import time


# AOSP frameworks/native/services/surfaceflinger/FrameTimeline/FrameTimeline.h
# Android 16 arm64, LP64 libc++. Relative to JankClassificationThresholds.
THRESHOLDS = struct.pack("<4q", 2_000_000, 4_000_000, 0, 2_000_000)
ITEMS = struct.Struct("<8q")
PAGE = 16384


def decode(mem, pos, minimum, maximum):
    # Never follow a guest pointer. Only inspect fields from one physical page.
    if pos % 8 or pos % PAGE < 88 or pos % PAGE + 40 > PAGE or pos + 40 > len(mem):
        return
    block = mem[pos-88:pos+40]
    if block[88:120] != THRESHOLDS:
        return
    token, = struct.unpack_from("<q", block)
    pred, deadline, expected, _, start, end, shown, desired = ITEMS.unpack_from(block, 8)
    if not minimum <= end <= maximum or not 0 < shown <= maximum:
        return
    if block != mem[pos-88:pos+40]:
        raise ValueError("Unstable FrameTimeline row")
    if (0 < token < 1 << 40 and 0 < pred < deadline <= expected <= maximum
            and 0 < start < end and not desired):
        return "display", (token, pred, deadline, expected, start, end, shown)
    if pos % PAGE < 168 or pos % PAGE + 169 > PAGE or pos + 169 > len(mem):
        return
    data = mem[pos-168:pos+169]
    token, _, pid, uid = struct.unpack_from("<qiii", data)
    layer, state, prediction = struct.unpack_from("<iii", data, 72)
    queue, drop = struct.unpack_from("<qq", data, 200)
    last, = struct.unpack_from("<q", data, 320)
    if (data[80:208] != block or state or drop or not 0 < pid < 4194304
            or not 0 <= uid < 100000 or not 0 < layer < 1 << 30
            or not -1 <= token < 1 << 40 or prediction not in (0, 1, 2)
            or not 0 < queue <= end or not 0 <= start <= end
            or not 0 <= last <= maximum or data[336] != 1):
        return
    if data != mem[pos-168:pos+169]:
        raise ValueError("Unstable SurfaceFrame row")
    return "surface", (pid, uid, layer, token, pred, deadline, expected, start,
                       queue, end, shown, desired, last)


def snapshot(mem, latest, offsets):
    rows = {"display": [], "surface": []}
    low, high = latest - 2_000_000_000, latest + 200_000_000
    for pos in offsets(mem, THRESHOLDS, 0):
        record = decode(mem, pos, low, high)
        if record:
            kind, row = record
            if len(rows[kind]) >= 512:
                raise ValueError("Too many FrameTimeline rows")
            rows[kind].append(row)
    return rows


def bounded_offsets(search, mem, key, start, *, chunk=4 << 20):
    """Limit the time a native search holds the GIL during preview capture."""
    if chunk <= 0 or not key or start < 0:
        raise ValueError("Invalid timeline search")
    for pos in range(start, len(mem), chunk):
        # A key can start on the final byte in a chunk. Stop one byte
        # short of including a start owned by the next chunk.
        yield from search(mem, key, pos, pos + chunk + len(key) - 1)
        time.sleep(0)


def sampler(*, concurrent=False):
    reader = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
    if reader["native_find"] is None:
        raise ValueError("Use the native scan helper for timed FrameTimeline sampling")

    def collect(mem, latest, gesture, *, canvas=False):
        start = time.monotonic()
        search = reader["literal_offsets"]
        def limited(m, key, start):
            return bounded_offsets(search, m, key, start)
        rows = snapshot(mem, latest, limited if concurrent else search)
        if canvas:
            measure = runpy.run_path(str(Path(__file__).with_name("audit-h4-canvas-map.py")))
            rows["canvas"] = measure["capture"](mem, rows["surface"], reader["literal_offsets"])
        rows.update(last_frame_ns=latest, scan_s=time.monotonic()-start,
                    after_contact_s=start-gesture)
        return rows

    return collect
