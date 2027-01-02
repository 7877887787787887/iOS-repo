"""Join Android 16 software Settings posts to timed HWC and virtual display frames."""
from pathlib import Path
import re
import runpy
import statistics

HERE = Path(__file__).resolve().parent
PERIOD = 16_666_667


def settings_process(check, mem):
    server = check["service_record"](mem)[0]
    return settings_identity(server, check["decoder"]["text_entries"](mem, b"ActivityManager"),
                             check["decoder"]["process_events"](mem, server, b"com.android.settings"))


def settings_identity(server, entries, events):
    """Require one Settings start and bind from the same verified system server."""
    starts = set()
    for uid, pid, seq, level, msg in entries:
        if uid == 1000 and pid == server and level == 4:
            match = re.match(rb"Start proc (\d+):com\.android\.settings/1000 for ", msg)
            if match:
                starts.add((seq, int(match[1])))
    events = set(events)
    if len(starts) != 1 or len(events) != 1:
        raise ValueError("Expected a single Settings start and bind")
    seq, pid = starts.pop()
    bound, proc, *detail = events.pop()
    if pid == server or proc != pid or bound <= seq or any(x is not None for x in detail):
        raise ValueError("Conflicting Settings identity")
    return pid


def unique(rows, size, key):
    result = {}
    for row in rows:
        if len(row) != size or not all(type(n) is int for n in row) or row[key] in result:
            raise ValueError("Malformed or duplicate FrameTimeline row")
        result[row[key]] = row
    return result


def ms(duration):
    return round(duration / 1e6, 3)


def draw_at_post(reader, pairs, post):
    """Compare wall and thread clocks for one matched draw, never unrelated maxima."""
    found = reader["match"](pairs, post)
    if found is None:
        return None
    end, (_, _, _, _, _, draw, cpu, _) = found
    # This difference includes blocking, scheduling and measurement error.
    # These timestamps alone cannot attribute a stall to any one cause.
    return dict(locked_ms=ms(draw), thread_cpu_ms=ms(cpu),
                wall_minus_cpu_ms=ms(draw-cpu), unlock_to_post_ms=ms(post-end))


def analyze(sample, frames, pid, canvas=None):
    # Each frame is the sequence, validation start, end of present, HWC
    # requested timestamp and VKMS flip from the verified direct route.
    display = unique(sample["display"], 7, 3)
    candidates = [s for s in sample["surface"] if s[:2] == [pid, 1000]]
    posts = []
    if canvas:
        reader, pairs, mode = canvas
        candidates = reader["corroborate"](candidates, pairs)
    surfaces = unique(candidates, 13, 10)
    missing, gaps, ready, actual_latch = [], [], [], []
    hosts, durations, layers = [], set(), set()
    previous = None
    for seq, validate, done, request, flip in frames:
        row = display.get(request)
        if not row:
            raise ValueError(f"No matching SurfaceFlinger target for {seq}")
        token, pred, deadline, expected, wake, end, signal = row
        if (not 0 < token < 1 << 40 or not 0 < pred < deadline == expected
                or not 0 < wake <= validate <= done <= end
                or not wake < signal <= flip or flip-signal >= PERIOD):
            raise ValueError(f"Display timing conflicts with HWC or flip at {seq}")
        durations.add(expected-pred)
        hosts.append(wake-pred)
        app = surfaces.get(signal)
        if app is None:
            missing.append(seq)
        else:
            _, _, layer, app_token, start, due, target, begin, post, acquired, _, desired, last = app
            if (layer <= 0 or (app_token, start, due, target, begin) != (-1, 0, 0, 0, 0)
                    or not 0 < desired <= post == acquired <= validate):
                raise ValueError(f"Unexpected software Canvas timing at {seq}")
            layers.add(layer)
            ready.append(wake-post)
            posts.append((seq, post))
            # Layer::updateLastLatchTime stores this frame's latch in the
            # following buffer's SurfaceFrame. The final one is unavailable.
            if previous:
                if not previous[2] <= last <= previous[3]:
                    raise ValueError(f"Unlinked prior latch at {seq}")
                actual_latch.append(last-previous[2])
        if previous:
            old_request, old_flip, old_wake, _, old_token = previous
            if not (token > old_token and wake > old_wake and request > old_request and flip > old_flip):
                raise ValueError("Reordered display timeline")
            if request-old_request > 25_000_000 or flip-old_flip > 25_000_000:
                item = dict(seq=seq, request_ms=ms(request-old_request), flip_ms=ms(flip-old_flip))
                if canvas and app is not None:
                    item["draw"] = draw_at_post(reader, pairs, post)
                # Compare with the *predicted* next wake using the observed
                # offset. No wake event exists for the missed target.
                if app is not None and request-old_request > 25_000_000:
                    nominal = old_request + PERIOD - (expected-pred)
                    item.update(post_minus_nominal_ms=ms(post-nominal), post_to_wake_ms=ms(wake-post))
                gaps.append(item)
        previous = request, flip, wake, validate, token
    if (len(layers) != 1 or len(durations) != 1 or not actual_latch
            or len(ready) * 10 < len(frames) * 9):
        raise ValueError("Insufficient or inconsistent software frame coverage")
    result = dict(frames=len(frames), matched_posts=len(ready), missing=missing,
                layer=layers.pop(), prediction_to_target_ms=ms(durations.pop()),
                median_post_to_wake_ms=ms(statistics.median(ready)),
                median_wake_delay_ms=ms(statistics.median(hosts)),
                median_wake_to_latch_ms=ms(statistics.median(actual_latch)), gaps=gaps)
    if canvas:
        result["canvas"] = reader["summarize"](pairs, posts, mode)
    return result


def audit(work, data, rows, history, keys, composer, map_mode=None):
    check = runpy.run_path(str(HERE / "check-h4-systemui.py"))
    nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
    canvas = None
    with nav["guest_memory"](work) as mem:
        pid = settings_process(check, mem)
        records = composer["entries"](mem)
        if map_mode:
            reader = runpy.run_path(str(HERE / "audit-h4-canvas-map.py"))
            live = any("canvas" in t for t in data["timeline"])
            events = (reader["snapshot_rows"](data["timeline"], pid) if live else
                      reader["entries"](mem, pid, check["decoder"]["literal_offsets"]))
            pairs, partial = reader["pair"](events, pid)
            canvas = reader, pairs, map_mode
    result = join(data, rows, history, keys, records, pid, canvas=canvas)
    if canvas:
        result.update(map_mode=map_mode, incomplete_pairs=partial,
                      map_source="final_swipe" if live else "stopped")
    return result


def join(data, rows, history, keys, records, pid, *, canvas=None):
    """Recheck saved FrameTimeline data against the exact gesture and commit windows."""
    short = data.get("short_trace", False)
    if short and (data.get("rapid") or len(data["timeline"]) != 6 or canvas):
        raise ValueError("Wrong input route for short trace")
    events = [(pts[0][0], data["events"][i+1][1][0][0])
              for i,(name,pts,_) in enumerate(data["events"]) if name.startswith("Scroll ")]
    commits = {row[0]: row for row in history}
    times = {seq: t for t, seq in data["frames"]}
    results = {}
    if len(commits) != len(history) or len(times) != len(data["frames"]):
        raise ValueError("Duplicate frame in timeline evidence")
    for key, sample, (event, following) in zip(keys, data["timeline"], events, strict=True):
        window = rows[key]["drm"]
        first, last = window["first_sequence"], window["last_sequence"]
        delay = sample["after_contact_s"]
        # The bars can update again after the content stops scrolling.
        latest = max(seq for seq, stamp in times.items() if stamp < event+delay)
        low, high, deadline = (.85, .95, 1.4) if short else (1.4, 1.5, 3.3)
        if short and data.get("settled_trace") and key == "down":
            low, high, deadline = (1.7, 1.8, 2.3) if data.get("late_scan") else (1.4, 1.5, 2.0)
        # A synchronous sample pauses preview polling. Require the next
        # record to be consecutive to exclude hidden frames in that gap.
        if short and latest + 2 not in times:
            raise ValueError("Unobserved presentation during idle time")
        if (not low <= delay <= high or not 0 < sample["scan_s"] < min(deadline,following-event-.5)-delay
                or latest < last or commits[latest][4] != sample["last_frame_ns"]
                or any(event+delay <= t <= event+delay+sample["scan_s"] for t in times.values())):
            raise ValueError("FrameTimeline scan outside verified idle time")
        frames = []
        for seq in range(first, last+1, 2):
            drm = commits[seq]
            hwc, = [r for r in records.values() if r[3] <= drm[2] <= r[4]]
            frames.append((seq, hwc[0], hwc[4], hwc[5], drm[6]))
        results[key] = analyze(sample, frames, pid, canvas)
    if len({r["layer"] for r in results.values()}) != 1:
        raise ValueError("Settings changed layer during the tour")
    return dict(settings_pid=pid, swipes=results)
