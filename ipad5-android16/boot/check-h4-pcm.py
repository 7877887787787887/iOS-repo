"""Correlate H4's silent ALSA device, AIDL speaker route and Android playback."""
import re

PREFIX = rb"\xff\xff\?J72VM ALSA "
CONTROL = re.compile(PREFIX + rb"control=(\d+) value=(\d+) uid=(\d+) pid=(\d+) end")
PLAY = re.compile(PREFIX + rb"playback rate=(\d+) channels=(\d+) uid=(\d+) pid=(\d+) end")
# printk removes the two-byte priority and the newline. The H4 raw ring
# retains the final two characters and newline in the unused block tail.
COUNTERS = re.compile(rb"\xff\xff\?J72VM PCM pid=(\d+) start=(\d+) stop=(\d+) queued=(\d+) advanced=(\d+) end(?:nd\n|\0)")


def counter_evidence(kernel):
    return {tuple(map(int, row)) for row in COUNTERS.findall(kernel)}


MARKS = re.compile(rb"\xff\xff\?J72VM marks pid=(\d+) start=(\d+) hits=(\d+) ids=([0-9a-f]+) "
                   rb"offsets=(\d+),(\d+),(\d+) end(?:nd\n|\0)")


def marker_evidence(kernel):
    return {(int(pid), int(start), int(hits), ids.decode("ascii"), int(a), int(b), int(c))
            for pid, start, hits, ids, a, b, c in MARKS.findall(kernel)}


STREAM = re.compile(rb"\xff\xff\?J72VM stream pid=(\d+) start=(\d+) n=(\d+) errors=(\d+) "
                    rb"first=(\d+) last=(\d+) end(?:nd\n|\0)")


DMA = re.compile(rb"\xff\xff\?J72VM dma pid=(\d+) start=(\d+) buffer=(\d+) period=(\d+) "
                 rb"threshold=(\d+) primed=(\d+) end(?:nd\n|\0)")


ACTIVE_PROBE = "e262c231ccc8fbd4b85263ef29a5bfc291215ef1c55a56a6494ab58fcfe9a48d"
STANDBY_PROBE = "0ed5553ea550e4790488a36b471b902a2fb8ca9f2f043350ff7d26c68bc1e9ce"
LEGACY_ACTIVE_PROBE = "42ea47e5b7928d02c63551ebc538c5bf059b547f6d9c4a8021df6c276a28f3f5"
SYNC_MODULE = "34203aa33d57b5cfa6d961aadb67d76e7a5766e0311f5f3407a6ec3159f20f4a"
TIMING_MODULE = "4d6d7828e9b20722c055c5c987650e4a023ca0878bf994c8b8e2f12b2cfe3669"
REFILL = re.compile(rb"\xff\xff\?J72VM refill pid=(\d+) start=(\d+) count=(\d+) gap=(\d+) "
                    rb"at=(\d+) min=(-?\d+) when=(\d+) tail=(\d+) end(?:nd\n|\0)")
REFILL_FIELDS = ("start_ms", "refills", "longest_gap_us", "gap_end_us", "min_lead_frames",
                 "min_lead_at_us", "stop_gap_us")


SYNC = re.compile(rb"\xff\xff\?J72VM sync pid=(\d+) start=(\d+) state=(\d+) xrun=(\d+) "
                  rb"late=(\d+) peak_ns=(\d+) end(?:nd\n|\0)")


def sync_evidence(kernel):
    return {tuple(map(int, row)) for row in SYNC.findall(kernel)}


def sync_record(rows, stream, pid=None):
    row, = rows
    worker, start, state, xrun, late, peak = row
    if (any(type(n) is not int or n < 0 for n in row) or not 0 < worker < 4194304
            or (pid is not None and worker != pid) or start != stream["start_ms"]
            or state > 8 or xrun != int(state == 4)
            or bool(late) != (peak > 21333334)):
        raise ValueError("Invalid PCM post-stop evidence")
    return dict(pid=worker, start_ms=start, state=state, xrun=bool(xrun),
                late_ticks=late, peak_ns=peak)


def refill_evidence(kernel):
    return {tuple(map(int, row)) for row in REFILL.findall(kernel)}


def refill_interval(rows, audio_pid, stream, dma):
    row, = set(rows)
    if row[0] != audio_pid:
        raise ValueError("Refill record from another service")
    return refill_timing(stream, dma, dict(zip(REFILL_FIELDS, row[1:], strict=True)))


def refill_timing(stream, dma, data):
    if (not isinstance(data, dict) or set(data) != set(REFILL_FIELDS)
            or any(type(x) is not int for x in data.values())):
        raise ValueError("Invalid DMA refill fields")
    span = (stream["stop_ms"] - stream["start_ms"]) * 1000
    end = span - data["stop_gap_us"]
    gap = data["longest_gap_us"]
    written = stream["queued"] - dma["primed"]
    if (data["start_ms"] != stream["start_ms"] or data["stop_gap_us"] < 0
            or not 0 < gap <= data["gap_end_us"] <= end + 2000
            or not 0 <= data["min_lead_at_us"] <= end + 2000
            or not -dma["period"] < data["min_lead_frames"] <= dma["buffer"]
            or not 0 < data["refills"] <= written
            or written > data["refills"] * dma["buffer"]
            or gap * data["refills"] < end - 2000):
        raise ValueError("Inconsistent DMA refill timing")
    return data


def dma_evidence(kernel):
    return {tuple(map(int, row)) for row in DMA.findall(kernel)}


def dma_interval(rows, audio_pid, stream, *, fine=False, reserve=False, six_burst=False):
    row, = set(rows)
    if row[0] != audio_pid:
        raise ValueError("DMA record from another audio service")
    return dma_geometry(stream, dict(zip(("start_ms", "buffer", "period", "threshold", "primed"),
                                         row[1:], strict=True)), fine=fine, reserve=reserve, six_burst=six_burst)


def dma_geometry(stream, data, *, fine=False, reserve=False, six_burst=False):
    if reserve and not fine:
        raise ValueError("Reserved DMA requires fine periods")
    if six_burst and not reserve:
        raise ValueError("Six bursts require reserved DMA")
    size = 24576 if six_burst else 20480 if reserve else 16384 if fine else 12288
    period = 1024 if fine else 2048
    primed = 12288 if reserve else 8192
    if (not isinstance(data, dict) or set(data) != {"start_ms", "buffer", "period", "threshold", "primed"}
            or any(type(n) is not int for n in data.values())
            or data["start_ms"] != stream["start_ms"] or data["buffer"] != size
            or data["period"] != period or data["threshold"] != size // 2 or data["primed"] != primed
            or stream["advanced"] % data["period"]
            or not 0 <= stream["queued"] - stream["advanced"] <= data["buffer"]):
        raise ValueError("Unexpected virtual DMA buffer or start")
    return data


def stream_evidence(kernel):
    return {tuple(map(int, row)) for row in STREAM.findall(kernel)}


PRESENT = re.compile(rb"frames=(\d+) request=(\d+) head=(\d+) atHead=(-?\d+) "
                     rb"complete=(\d+) presented=(-?\d+) age=(-?\d+)")


def paired_presentations(primary, backup):
    """Choose one complete sequence. Reject conflicting or interleaved copies."""
    channels = [sorted(set(rows), key=lambda r: r[2]) for rows in (primary, backup)]
    counts = [len(rows) for rows in channels]
    if sorted(counts) not in ([2, 3], [3, 3]):
        raise ValueError(f"Incomplete or excess presentation records {counts}")
    complete = channels[counts.index(3)]
    index = {row[4]: i for i, row in enumerate(complete)}
    if len(index) != 3:
        raise ValueError("Duplicate presentation payload")
    merged = []
    for channel, rows in enumerate(channels):
        for uid, pid, seq, level, payload in rows:
            if ((uid, pid) != complete[0][:2] or uid != 2000 or level != 4 or payload not in index):
                raise ValueError("Conflicting presentation copies")
            merged.append((seq, 2 * index[payload] + channel))
    seqs, order = zip(*sorted(merged))
    if len(set(seqs)) != len(seqs) or list(order) != sorted(set(order)):
        raise ValueError("Reordered presentation copies")
    return set(complete)


def presentation_records(events, clocks, repeats):
    """Each timestamp sample precedes the matching short track completion."""
    clock, = set(clocks)
    ends = [clock, *sorted(set(repeats))]
    samples = sorted(set(events))
    if len(ends) != 3 or len(samples) != 3:
        raise ValueError("Expected three Android presentation records")
    previous = 0
    result = []
    for event, end in zip(samples, ends):
        match = PRESENT.fullmatch(event[4])
        if (not match or event[:2] != clock[:2] or event[:2] != end[:2]
                or event[0] != 2000 or not previous < event[2] < end[2] or event[3] != 4):
            raise ValueError("Unrelated Android presentation record")
        previous = end[2]
        result.append(dict(zip(("frames", "request_ms", "head_ms", "at_head",
                                "complete_ms", "presented", "age_ms"), map(int, match.groups()))))
    return result


def presentation(first, extra, marks, records):
    """Cross-check mixer consumption, Android timestamps and driver progress."""
    if not isinstance(records, list) or len(records) != 3 or len(extra) != 2 or len(marks) != 3:
        raise ValueError("Missing presentation timing")
    fields = {"frames", "request_ms", "head_ms", "at_head", "complete_ms", "presented", "age_ms"}
    for frames, track, marker, record in zip((24000, 48000, 96000), [first, *extra], marks, records):
        if (not isinstance(record, dict) or set(record) != fields
                or any(type(x) is not int for x in record.values())):
            raise ValueError("Invalid presentation fields")
        request, finish = track["request_ms"], track["complete_ms"]
        # The last 32-frame sequence begins at 7/8 of each short track.
        tail = marker[-1] + frames // 8 - 32
        if (record["frames"] != frames or record["presented"] != frames
                or record["request_ms"] != request or record["complete_ms"] != finish
                or not request < record["head_ms"] <= finish
                or not -1 <= record["at_head"] <= frames or not 0 <= record["age_ms"] <= 500
                or finish - record["age_ms"] < request or tail > track["advanced"]):
            raise ValueError(f"Incomplete presentation for {frames} frames")
        elapsed = finish - record["age_ms"] - track["start_ms"]
        if tail > (elapsed + 2) * 48:
            raise ValueError(f"Early presentation for {frames} frames at {elapsed} ms, "
                             f"marker tail {tail} requires {tail / 48:.3f} ms")
    return records


def split_diagnostic(rows, audio_pid, markers, underruns):
    """Describe confirmed restarts in a rejected streaming interval."""
    detail = f"Expected one marked virtual PCM interval, found {len(markers)}"
    # Only attribute restarts to a unique, ordered chain from one HAL.
    # Do not combine split intervals into a successful presentation.
    runs = []
    for pid, start, *_ in markers:
        matches = [r for r in rows if r[:2] == (pid, start)]
        if pid != audio_pid or len(matches) != 1 or matches[0][2] <= start:
            break
        runs.append(matches[0])
    pairs = list(zip(runs, runs[1:]))
    if len(runs) == len(markers) and all(a[2] < b[1] for a, b in pairs):
        for (_, _, stop, queued, advanced), (_, restart, *_) in pairs:
            detail += (f"; HAL {audio_pid} stopped at {stop} ms, restarted at {restart} ms, "
                       f"gap {restart - stop} ms, queued minus advanced {queued - advanced} frames")
        counts = "+".join(str(m[2]) for m in markers)
        detail += f", markers {counts}, AudioTrack underruns {underruns}"
    return detail


def streamed(rows, audio_pid, prior, events, taps, stamps, previous):
    """Require a single driver run for all 128 blocks of the streaming track."""
    def single(items, name):
        values = list(items)
        if len(values) != 1:
            raise ValueError(f"Expected one {name}, found {len(values)}")
        return values[0]

    tap = single(set(taps), "decoded tap")
    event = single(set(events), "streaming AudioTrack record")
    before = max(row[2] for row in prior)
    message = re.fullmatch(rb"request=(\d+) complete=(\d+) frames=(\d+) underruns=(\d+) final=(\d+) "
                           rb"atHead=(-?\d+) drained=(\d+) presented=(-?\d+) age=(-?\d+)", event[4])
    if (not message or event[0] != 2000 or event[:2] != tap[:2] or not before < event[2] < tap[2]
            or event[3] != 4):
        raise ValueError("Invalid streaming AudioTrack record")
    request, complete, frames, underruns, final, at_head, drained, presented, age = map(int, message.groups())
    markers = sorted(set(stamps))
    if len(markers) > 1:
        raise ValueError(split_diagnostic(rows, audio_pid, markers, underruns))
    driver = single(markers, "marked virtual PCM interval")
    pid, start, blocks, errors, first, last = driver
    if pid != audio_pid:
        raise ValueError("Unexpected streaming HAL")
    stream = single(((a, b, q, h) for p, a, b, q, h in rows if p == audio_pid and a == start),
                    "matching stream counter")
    _, stop, queued, advanced = stream
    return continuity(previous, dict(start_ms=start, stop_ms=stop, request_ms=request, complete_ms=complete,
                                    frames=frames, underruns=underruns, final=final, blocks=blocks, errors=errors,
                                    at_head=at_head, drained_ms=drained, presented=presented, age_ms=age,
                                    first=first, last=last, queued=queued, advanced=advanced))


def continuity(previous, data):
    keys = {"request_ms", "complete_ms", "frames", "underruns", "final", "start_ms", "stop_ms",
            "queued", "advanced", "blocks", "errors", "first", "last"}
    keys.update(("at_head", "drained_ms", "presented", "age_ms"))
    if not isinstance(data, dict) or set(data) != keys or any(type(v) is not int for v in data.values()):
        raise ValueError("Unexpected stream fields")
    request, complete = data["request_ms"], data["complete_ms"]
    start, stop = data["start_ms"], data["stop_ms"]
    # AudioTrack's playback head can lead the virtual card by buffered
    # frames. Use the card presentation timestamp for driver overlap.
    presented_ms = data["drained_ms"] - data["age_ms"]
    head_ms = complete - request
    overlap_ms = min(presented_ms, stop) - max(request, start)
    if not 31800 <= head_ms <= 32500:
        raise ValueError(f"Streaming playback head {head_ms} ms outside 31800..32500 ms "
                         f"(presentation {presented_ms - request} ms)")
    if overlap_ms < 31750:
        raise ValueError(f"Streaming driver overlap {overlap_ms} ms below 31750 ms")
    if data["blocks"] != 128 or data["errors"] != 0:
        raise ValueError(f"Streaming markers {data['blocks']}/128, sequence or spacing errors {data['errors']}")
    if (request < previous["complete_ms"] + 6000 or start <= previous["stop_ms"]
            or data["frames"] != 1536000 or data["underruns"] != 0 or data["final"] not in (0, 1)
            or not 1536000 <= data["advanced"] <= data["queued"]
            or data["advanced"] > (stop - start + 2) * 48
            or data["first"] < 6032 or data["last"] - data["first"] != 127 * 12000
            # The final 32-frame stamp starts halfway through its block.
            or data["last"] + 6000 - 32 > data["advanced"]):
        raise ValueError("Discontinuous streaming playback")
    drained = data["drained_ms"]
    if (not complete <= drained <= request + 32500 or data["presented"] != data["frames"]
            or not -1 <= data["at_head"] <= data["frames"] or not 0 <= data["age_ms"] <= 500
            or data["last"] + 6000 - 32 > (presented_ms - start + 2) * 48):
        raise ValueError("Incomplete streaming presentation")
    return data


def stereo(first, extra, markers):
    """Match each channel pair to its stream and exact frame spacing."""
    if isinstance(markers, list):
        for row in markers:
            if isinstance(row, list) and row[1:] == [4, "0", 0, 0, 0]:
                raise ValueError(f"Playback rewind or jump beyond the ring in interval {row[0]}")
    if not isinstance(markers, list) or len(markers) != 3 or len(extra) != 2:
        raise ValueError("Expected three marked playback streams")
    for index, (row, track) in enumerate(zip(markers, [first, *extra])):
        if (not isinstance(row, list) or len(row) != 6 or
                any(type(value) is not int for value in row[:2] + row[3:])):
            raise ValueError("Invalid stereo record")
        start, hits, ids, a, b, c = row
        frames = (24000, 48000, 96000)[index]
        if (start != track["start_ms"] or hits != 3 or ids != ("123", "456", "789")[index]
                or not (0 < a < b < c <= track["advanced"])
                or b - a != frames * 3 // 8 or c - b != b - a
                or a < frames // 8 + 32):
            raise ValueError("Missing, reordered or mistimed stereo markers")
    return markers


def measured(rows, audio_pid, probe, clocks):
    """Correlate the real AudioTrack request with one virtual PCM stream."""
    clock, = set(clocks)
    speaker, = set(probe)
    match = re.fullmatch(rb"request=(\d+) complete=(\d+)", clock[4])
    if (not match or clock[0] != 2000 or clock[:2] != speaker[:2] or
            clock[2] >= speaker[2] or clock[3] != 4):
        raise ValueError("Invalid AudioTrack clock sample")
    request, complete = map(int, match.groups())
    return match_stream(rows, audio_pid, request, complete)


def match_stream(rows, audio_pid, request, complete):
    # Android and the kernel driver both use elapsed time including sleep.
    matches = [(start, stop, queued, advanced) for pid, start, stop, queued, advanced in rows
               if pid == audio_pid and start < complete and stop > request]
    if len(matches) != 1:
        raise ValueError("Missing or ambiguous playback interval")
    start, stop, queued, advanced = matches[0]
    return interval(start_ms=start, stop_ms=stop, request_ms=request, complete_ms=complete,
                    queued=queued, advanced=advanced)


def repeated(rows, audio_pid, probe, repeats, decoded_tap, first):
    """Only accept two additional AudioTracks from the original probe."""
    speaker, = set(probe)
    decoded, = set(decoded_tap)
    if speaker[0] != 2000 or decoded[:2] != speaker[:2]:
        raise ValueError("Mismatched repeated PCM process")
    seq = speaker[2]
    extra = []
    for uid, pid, current, priority, message in sorted(set(repeats)):
        match = re.fullmatch(rb"request=(\d+) complete=(\d+) frames=(\d+) rate=48000 channels=2", message)
        if (not match or (uid, pid) != speaker[:2] or not seq < current < decoded[2] or priority != 4):
            raise ValueError("Invalid repeated AudioTrack event")
        seq = current
        request, complete, frames = map(int, match.groups())
        extra.append(dict(frames=frames, **match_stream(rows, audio_pid, request, complete)))
    return series(first, extra)


def series(first, extra):
    if not isinstance(extra, list) or len(extra) != 2:
        raise ValueError("Expected two additional PCM samples")
    previous = first
    for row, frames, pause in zip(extra, (48000, 96000), (6000, 7000)):
        if (not isinstance(row, dict) or set(row) != set(first) | {"frames"}
                or type(row["frames"]) is not int or row["frames"] != frames):
            raise ValueError("Unexpected repeated PCM fields")
        sample = interval(**{key: row[key] for key in first})
        request, complete = sample["request_ms"], sample["complete_ms"]
        duration = frames // 48
        elapsed = complete - request
        overlap = min(sample["stop_ms"], complete) - max(sample["start_ms"], request)
        if request < previous["complete_ms"] + pause or sample["start_ms"] <= previous["stop_ms"]:
            raise ValueError(f"Repeated playback intervals too close for {frames} frames")
        if not duration - 100 <= elapsed <= duration + 500:
            raise ValueError(f"Repeated playback {frames} frames took {elapsed} ms, "
                             f"expected {duration - 100}..{duration + 500} ms")
        if overlap < duration - 150 or sample["advanced"] < frames:
            raise ValueError(f"Repeated playback {frames} frames had {overlap} ms overlap "
                             f"and advanced {sample['advanced']} frames")
        previous = sample
    return extra


def interval(*, start_ms, stop_ms, request_ms, complete_ms, queued, advanced):
    start, stop, request, complete = start_ms, stop_ms, request_ms, complete_ms
    if any(type(value) is not int for value in (start, stop, request, complete, queued, advanced)):
        raise ValueError("Invalid virtual PCM counter type")
    if not (0 < request < complete and 400 <= complete - request <= 3500 and 0 < start < stop
            and min(stop, complete) - max(start, request) >= 350
            and 24000 <= advanced <= queued and advanced <= (stop - start + 2) * 48):
        raise ValueError("Insufficient virtual ALSA playback")
    return dict(start_ms=start, stop_ms=stop, request_ms=request, complete_ms=complete,
                queued=queued, advanced=advanced)


def route(kernel):
    ready = kernel.find(b"\xff\xff?J72VM ALSA stereo ready")
    rows = list(CONTROL.finditer(kernel))
    if ready < 0 or len(rows) < 3 or rows[0].start() <= ready:
        raise ValueError("Missing ALSA mixer setup")
    first = [tuple(map(int, m.groups())) for m in rows[:3]]
    pid = first[0][-1]
    if (not 1 < pid < 4194304 or first != [
            (0, 0, 1041, pid), (1, 1, 1041, pid), (2, 1, 1041, pid)]):
        raise ValueError("Invalid Android speaker route")
    return pid


def started(kernel, pid):
    rows = [tuple(map(int, row)) for row in PLAY.findall(kernel)]
    if not rows:
        return False
    if rows != [(48000, 2, 1041, pid)]:
        raise ValueError("Unexpected ALSA playback process or format")
    return True


def decoded(probe, tap, effects, sound, codecs):
    """Require a positive callback from the same post-playback probe."""
    first, second = set(probe), set(tap)
    if len(first) != 1 or len(second) != 1:
        raise ValueError("Missing or conflicting tap decode")
    uid, pid, seq, level, message = second.pop()
    speaker = first.pop()
    if ((uid, pid) != speaker[:2] or uid != 2000 or seq <= speaker[2] or level != 4
            or message != b"SoundPool decoded Effect_Tick.ogg"):
        raise ValueError("Unrelated SoundPool result")
    for rows in (effects, sound):
        if any(row[3] >= 5 for row in rows):
            raise ValueError("Sound effect load warning or error")
    stores = {msg for _, _, _, _, msg in codecs if b"Codec2 services" in msg}
    if stores != {b'Available Codec2 services: "software"'}:
        raise ValueError("Missing or conflicting software codec service")


def picture_profile(probe, tap, codecs, media):
    # Check the positive decoder evidence between the verified playback
    # and the successful callback in the same probe process.
    first, second = set(probe), set(tap)
    if len(first) != 1 or len(second) != 1:
        raise ValueError("Missing or conflicting profile boundaries")
    start, end = first.pop(), second.pop()
    if (start[:2] != end[:2] or start[0] != 2000 or not start[2] < end[2]
            or start[3:] != (4, b"speaker frames=24000 rate=48000 channels=2")
            or end[3:] != (4, b"SoundPool decoded Effect_Tick.ogg")):
        raise ValueError("Unexpected profile probe")
    # Video still uses the default profile. Attribute its warning only with
    # an unambiguous HEVC configuration in another process. Fail closed on
    # incomplete log retention, concurrent configurations or probe errors.
    codecs = set(codecs)
    video = 0
    hevc = b"Created component [c2.android.hevc.decoder] for [c2.android.hevc.decoder]"
    ready = b"[c2.android.hevc.decoder] buffers are bound to CCodec for this session"
    for uid, pid, seq, level, message in set(media):
        if level < 5 or b"Media Quality Service not found" not in message:
            continue
        history = sorted((n, p, m) for u, i, n, p, m in codecs
                         if (u, i) == (uid, pid) and n < seq and
                         (m.startswith(b"Created component") or b"buffers are bound" in m))
        if (pid == start[1] or not history or history[-1][1:] != (4, hevc)
                or (uid, pid, seq + 1, 3, ready) not in codecs):
            raise ValueError("Retained picture service lookup error")
        video += 1
    created = b"Created component [c2.android.vorbis.decoder] for [c2.android.vorbis.decoder]"
    bound = b"[c2.android.vorbis.decoder] buffers are bound to CCodec for this session"
    rows = sorted({(seq, level, msg) for uid, pid, seq, level, msg in codecs
                   if (uid, pid) == start[:2] and start[2] < seq < end[2] and msg in (created, bound)})
    if [row[1:] for row in rows] != [(4, created), (3, bound)] or rows[0][0] >= rows[1][0]:
        raise ValueError("Missing Vorbis decoder configuration")
    return video


def resource_failures(mem, header):
    # CCodecResources has no LOG_TAG. ALOGE can appear under FuseDaemon,
    # mediaserver or any other client. Match a complete logd text record.
    prefix = b"Failed to query component interface for required system resources: "
    for hit in re.finditer(b"\0" + prefix, mem):
        stop = hit.start()
        begin = max(header.size, stop - 256)
        tag = re.search(rb"[\x06\x07][^\x00-\x1f]{1,255}$", mem[begin:stop])
        if not tag:
            continue
        start = begin + tag.start()
        fields = header.unpack_from(mem, start - header.size)
        uid, pid, tid, seq, _, ns, length = fields
        if not (0 < pid < 4194304 and 0 < tid < 4194304 and 0 < seq < 1 << 48
                and ns < 10**9 and stop + 1 + len(prefix) < start + length <= len(mem)
                and length <= 4068):
            continue
        message = mem[stop + 1:start + length]
        if (message.startswith(prefix) and re.fullmatch(rb"-?\d+\x00", message[len(prefix):])
                and header.unpack_from(mem, start - header.size) == fields):
            yield uid, pid, seq, mem[start], message[:-1]


def layer_windows(probe, key):
    rows = sorted(set(probe), key=lambda r: r[2])
    expected = [b"begin windows",
                b"RGBA8 64x32 pixels=2 queued=1 SwiftShader",
                b"RGB10_A2 64x32 pixels=2 queued=1 SwiftShader",
                b"FP16 64x32 pixels=2 queued=1 SwiftShader",
                b"windows released"]
    if (key[0] != 2000 or key[1] <= 0 or len({r[2] for r in rows}) != len(expected)
            or any(r[:2] != key or r[3] != 4 for r in rows) or [r[4] for r in rows] != expected):
        raise ValueError("Incomplete EGL window pixels, queue or release evidence")


def hevc_pixels(probe, decisions, codecs, client_logs):
    rows = sorted(set(probe), key=lambda r: r[2])
    if (len(rows) != 2 or rows[0][:2] != rows[1][:2] or rows[0][0] != 2000
            or rows[0][3:] != (4, b"begin software HEVC")
            or rows[1][3:] != (4, b"HEVC frames=3 samples=18432 timestamps=3 eos=1 looper=exited")):
        raise ValueError("Incomplete HEVC pixel test")
    key = rows[0][:2]
    # Java may return before native release. Include messages after the
    # last test marker as well as failures while the probe was running.
    own = {r for r in client_logs if r[:2] == key}
    if any(r[3] >= 6 or r[4].startswith(b"release --") for r in own):
        raise ValueError("HEVC Codec2 client failure")
    if not any(rows[0][2] < r[2] < rows[1][2] and r[3:] ==
               (4, b'Available Codec2 services: "software"') for r in own):
        raise ValueError("Missing HEVC software service evidence")
    def belongs(row):
        return row[:2] == key and rows[0][2] < row[2] < rows[1][2]
    created = b"Created component [c2.android.hevc.decoder] for [c2.android.hevc.decoder]"
    bound = b"[c2.android.hevc.decoder] buffers are bound to CCodec for this session"
    events = sorted({(r[2], r[3], r[4]) for r in codecs if belongs(r)
                     and (r[4].startswith(b"Created component") or b"buffers are bound to CCodec" in r[4])})
    caps = {r for r in decisions if r[:2] == key}
    if len(caps) != 1 or [r[1:] for r in events] != [(4, created), (3, bound)]:
        raise ValueError("Missing HEVC probe configuration")
    cap, = caps
    if (not belongs(cap) or not events[0][0] < events[1][0] < cap[2] or cap[3] != 3
            or not re.fullmatch(rb"\[c2\.android\.hevc\.decoder#\d{1,3}\] absent index=0x60010821 descriptors=[1-9]\d{0,3}", cap[4])):
        raise ValueError("Unrelated HEVC probe decision")
    return key


def video_check(decisions, codecs, resources, picture_errors):
    if picture_errors or any(True for _ in resources):
        raise ValueError("Retained video picture or resource error")
    creates = b"Created component [c2.android.hevc.decoder] for [c2.android.hevc.decoder]"
    ready = b"[c2.android.hevc.decoder] buffers are bound to CCodec for this session"
    byte_buffer = b"Client requested ByteBuffer mode decoder w/o color format set: using default planar color format"
    video = {r for r in decisions if r[4].startswith(b"[c2.android.hevc.decoder#")}
    if len(video) != 1:
        raise ValueError("Expected one HEVC capability decision")
    uid, pid, end, priority, msg = video.pop()
    match = re.fullmatch(rb"\[c2\.android\.hevc\.decoder#(\d{1,3})\] absent index=0x60010821 descriptors=([1-9]\d{0,3})", msg)
    if not match or priority != 3 or int(match[1]) > 996 or int(match[2]) > 4096:
        raise ValueError("Malformed HEVC capability decision")
    events = sorted({(s, level, m) for u, p, s, level, m in codecs
                     if (u, p) == (uid, pid) and s < end and
                     (m.startswith(b"Created component") or b"buffers are bound to CCodec" in m
                      or m == byte_buffer)})
    if (len(events) < 3 or [r[1:] for r in events[-3:]] != [(4, creates), (3, ready), (3, byte_buffer)]
            or not events[-3][0] < events[-2][0] < events[-1][0] < end):
        raise ValueError("Missing ordered HEVC ByteBuffer configuration")
    return int(match[2])


def capability_check(probe, tap, decisions, faults, resources):
    # picture_profile has already checked both boundaries and decoder order.
    start, = set(probe)
    finish, = set(tap)
    rows = set(decisions)
    relevant = {row for row in rows if row[:2] == start[:2] and start[2] < row[2] < finish[2]}
    if not relevant or not rows:
        raise ValueError("Missing capability evidence")
    result = {"usage": 0, "resources": 0}
    for row in rows:
        match = re.fullmatch(rb"\[c2\.android\.vorbis\.decoder#\d{1,3}\] absent index="
                             rb"(0x5200081c|0x60010821) descriptors=([1-9]\d{0,3})", row[4])
        if not match or row[3] != 3 or int(match[2]) > 4096:
            raise ValueError("Unexpected capability evidence")
        field = "usage" if match[1] == b"0x5200081c" else "resources"
        result[field] += 1
    if (sum(b"index=0x5200081c " in row[4] for row in relevant) != 1
            or not result["resources"]):
        raise ValueError("Missing Vorbis tuning decision")
    if any(row[3] >= 6 for row in faults):
        raise ValueError("Retained component interface error")
    if any(row[3] >= 6 and b"required system resources" in row[4] for row in resources):
        raise ValueError("Retained component resource error")
    return result


def verify(playback, probe, system, alsa, audio_pid, server, after):
    if not playback:
        raise ValueError("Missing kernel PCM start")
    events = set(probe)
    if len(events) != 1:
        raise ValueError("Missing or conflicting AudioTrack proof")
    uid, pid, completed, level, msg = events.pop()
    if (uid != 2000 or pid == server or completed <= after or level != 4 or
            msg != b"speaker frames=24000 rate=48000 channels=2"):
        raise ValueError("Invalid AudioTrack proof")
    found = False
    for uid, pid, seq, level, msg in system:
        if level >= 6:
            raise ValueError("Retained AudioSystem error")
        if uid == 1000 and pid == server:
            found = True
    if not found:
        raise ValueError("Missing system server AudioSystem evidence")
    active = False
    for uid, pid, seq, level, msg in alsa:
        if level >= 5:
            if msg == b"refinePosition: no opened devices":
                raise ValueError("ALSA position queried without open devices")
            raise ValueError("ALSA warning or error")
        if (uid == 1041 and pid == audio_pid and seq > completed and
                msg == b"teardownIo: closing PCM devices"):
            active = True
    if not active:
        raise ValueError("Missing ALSA worker close after playback")
