"""Time CPU Canvas buffer access in a stopped J72t ARM64 VM using guest clocks."""
import statistics
import struct

EVENT = struct.Struct("<8s4IQ4q")
TAG = b"J7C4MAP1"
USAGE = 0xa20  # SW read/write often and texture
MAX_DELAY = 4_000_000


def entries(mem, pid, offsets):
    for pos in offsets(mem, TAG, 0):
        if pos % 64 or pos+64 > len(mem):
            continue
        tag, *row = EVENT.unpack_from(mem, pos)
        if tag == TAG and row[1] == pid:
            yield tuple(row)


def capture(mem, surfaces, offsets):
    """Save only timing rows for UID 1000 surface producers before app freeze."""
    candidates = {s[0] for s in surfaces if s[1] == 1000}
    result = []
    for pos in offsets(mem, TAG, 0):
        if pos % EVENT.size or pos+EVENT.size > len(mem):
            continue
        buf = mem[pos:pos+EVENT.size]
        tag, *row = EVENT.unpack(buf)
        if tag != TAG or row[1] not in candidates:
            continue
        if buf != mem[pos:pos+EVENT.size] or len(result) >= 2048:
            raise ValueError("Unstable or excessive Canvas timing rows")
        result.append(row)
    if not result:
        raise ValueError("No live Canvas timing rows")
    return result


def snapshot_rows(samples, pid):
    if (any("canvas" in s for s in samples[:-1]) or not samples
            or pid not in {s[0] for s in samples[-1]["surface"] if s[1] == 1000}):
        raise ValueError("Expected Settings on the final swipe")
    rows = samples[-1]["canvas"]
    if (not isinstance(rows, list) or not 0 < len(rows) <= 2048 or
            any(len(r) != 9 or any(type(x) is not int for x in r) for r in rows)):
        raise ValueError("Invalid live Canvas timing data")
    selected = [tuple(r) for r in rows if r[1] == pid]
    if not selected or any(r[6] > samples[-1]["last_frame_ns"]+200_000_000 for r in selected):
        raise ValueError("Canvas timing outside the selected swipe history")
    return selected


def pair(records, pid):
    rows = {}
    for row in records:
        seq, proc, handle, op, usage, start, end, cpu_in, cpu_out = row
        if (not 0 < seq <= 1024 or proc != pid or not 0 < handle < 1 << 32
                or op not in (0x301, 0x305, 0x311, 0x315, 0x302, 0x312)
                or usage != USAGE or rows.setdefault(seq, row) != row):
            raise ValueError("Conflicting Canvas map identity or access")
    partial = []
    pairs = {}
    for seq in range(1, max(rows, default=0)+1, 2):
        a, b = rows.get(seq), rows.get(seq+1)
        if (not a or not b or not 0 < a[5] <= a[6] <= b[5] <= b[6] < a[5]+1_000_000_000
                or not 0 < a[7] <= a[8] <= b[7] <= b[8] < a[7]+1_000_000_000):
            partial.append(seq)
            continue
        if (a[2] != b[2] or a[3] & 3 != 1 or b[3] & 3 != 2 or (a[3]^b[3]) & 16
                or b[6] in pairs or b[7]-a[8] > b[5]-a[6]+100_000):
            raise ValueError("Mismatched Canvas buffer or CPU time")
        pairs[b[6]] = (seq, a[2], bool(a[3]&4), bool(a[3]&16),
                       a[6]-a[5], b[5]-a[6], b[7]-a[8], b[6]-b[5])
    if not pairs or len(partial) > 8:
        raise ValueError("Incomplete Canvas mapping history")
    return pairs, partial


def window_draws(pairs, history, window):
    """Measure Settings unlocks between the first and last DRM submissions.

    The clocks share a guest time base. Only the separate FrameTimeline
    audit can attribute one particular unlock to a given displayed frame.
    """
    first, last = window["first_sequence"], window["last_sequence"]
    if not 0 < first < last or first % 2 or last % 2:
        raise ValueError("Invalid Canvas measurement window")
    submits = {r[0]: r[2] for r in history}
    stamps = [submits.get(seq, 0) for seq in range(first, last+1, 2)]
    if (len(submits) != len(history) or len(stamps) != window["commits"]
            or stamps != sorted(set(stamps)) or stamps[0] <= 0):
        raise ValueError("Incomplete Canvas window history")
    draws = [row for end, row in sorted(pairs.items()) if stamps[0] < end <= stamps[-1]]
    if (len(draws)*10 < 9*(len(stamps)-1) or not all(r[3] for r in draws)
            or any(a[0] >= b[0] for a, b in zip(draws, draws[1:]))):
        raise ValueError("Insufficient or unretained Canvas activity during motion")
    return dict(draws=len(draws), buffers=len({r[1] for r in draws}),
                fresh=sum(int(r[2]) for r in draws),
                median_draw_ms=round(statistics.median(r[5] for r in draws)/1e6, 3),
                median_cpu_ms=round(statistics.median(r[6] for r in draws)/1e6, 3),
                worst_draw_ms=round(max(r[5] for r in draws)/1e6, 3))


def match(pairs, post):
    near = [(end, entry) for end, entry in pairs.items() if 0 <= post-end <= MAX_DELAY]
    if len(near) > 1:
        raise ValueError("Ambiguous Canvas unlock")
    return near[0] if near else None


def corroborate(rows, pairs):
    # Duplicate surface records are accepted only with an independent,
    # unambiguous unlock of the same process immediately before the post.
    seen, result = {}, []
    for row in rows:
        if row[10] in seen:
            if row != seen[row[10]] or not match(pairs, row[8]):
                raise ValueError("Conflicting or uncorroborated surface record")
            continue
        seen[row[10]] = row
        result.append(row)
    return result


def summarize(pairs, posts, mode):
    timings, missing, fresh, held = [], [], [], []
    for sequence, post in posts:
        found = match(pairs, post)
        if found is None:
            missing.append(sequence)
            continue
        end, (serial, handle, created, retained, lock, draw, cpu, unlock) = found
        if timings and timings[-1][0] >= serial:
            raise ValueError("Duplicate or reordered Canvas draw")
        if created:
            fresh.append(sequence)
        if retained:
            held.append(sequence)
        timings.append((serial, lock, draw, cpu, unlock, post-end))
    if (mode not in ("trace", "hold") or not timings or len(timings)*10 < 9*len(posts)
            or (mode == "trace" and held) or (mode == "hold" and len(held) != len(timings))):
        raise ValueError("Insufficient Canvas coverage or incorrect mapping mode")
    metrics = {}
    for i, key in enumerate(("map", "locked", "thread_cpu", "unlock", "post_delay"), 1):
        vals = [row[i] for row in timings]
        metrics[key] = dict(median=round(statistics.median(vals)/1e6, 3),
                            maximum=round(max(vals)/1e6, 3))
    return dict(matched=len(timings), missing=missing, new_mappings=len(fresh),
                retained=len(held), ms=metrics)
