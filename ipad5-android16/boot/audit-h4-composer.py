"""Match stopped VM Composer3 records against the timed VKMS swipe history."""
import argparse
import json
from pathlib import Path
import re
import runpy
import statistics
import struct

HERE = Path(__file__).resolve().parent
MAGIC = b"H4FRAME1"
ENTRY = struct.Struct("<8sQ6q")


def entries(mem):
    """Each 64-byte slot stays in one 16 KiB guest page."""
    records = {}
    for pos in history_slots(mem, MAGIC):
        magic, seq, start, end, target, present, done, desired = ENTRY.unpack_from(mem, pos)
        if not (magic == MAGIC and 0 < seq < 2**32 and 0 < present <= done):
            continue
        if seq in records or len(records) >= 1024:
            raise ValueError("Ambiguous HWC history")
        records[seq] = (start, end, target, present, done, desired)
    if not records:
        raise ValueError("Missing VM composer history")
    return records


def renderer_calls(mem):
    """Select SurfaceFlinger using its UID, log tag and independently checked PID property."""
    profile = runpy.run_path(str(HERE / "profile-h4-launch.py"))
    reader = profile["logd"]["text_entries"]
    pids = {pid for uid, pid, *_ in reader(mem, b"SurfaceFlinger") if uid == 1000}
    if len(pids) != 1:
        raise ValueError("Expected one SurfaceFlinger process")
    pid = pids.pop()
    confirm = runpy.run_path(str(HERE / "h4-vm-pacing.py"))["confirm"]
    confirm(mem, b"init.svc_debug_pid.surfaceflinger", str(pid).encode())
    confirm(mem, b"init.svc.surfaceflinger", b"running")
    calls = {}
    incomplete = 0
    for row in reader(mem, b"J72GpuTime"):
        if row[:2] != (1000, pid):
            continue
        parsed = profile["driver_events"]([row], pid, surfaceflinger=True)
        if not parsed:
            incomplete += 1
        elif calls.setdefault(row[2], parsed[0]) != parsed[0]:
            raise ValueError("Conflicting SwiftShader entries")
    if not calls:
        raise ValueError("Missing renderer timing records")
    return sorted(calls.values()), incomplete


def slots(mem, marker):
    # Page migration may leave a full, byte-identical copy of a history
    # page in stopped guest RAM. Keep every conflicting or partial page
    # and all repeated validations within a page for the strict check.
    full_pages = set()
    skip_to = 0
    for m in re.finditer(marker, mem):
        pos = m.start()
        if pos < skip_to:
            continue
        if pos % 16384 == 0:
            page = bytes(mem[pos:pos+16384])
            if len(page) == 16384 and all(page[i:i+8] == marker for i in range(0, 16384, ENTRY.size)):
                if page in full_pages:
                    skip_to = pos + 16384
                    continue
                if len(full_pages) >= 16:
                    raise ValueError("Excess HWC history pages")
                full_pages.add(page)
        if pos % ENTRY.size == 0 and pos + ENTRY.size <= len(mem):
            yield pos


def history_slots(mem, marker):
    # RAM may also retain an earlier zero-filled snapshot of an actively
    # growing page. Only a unique, complete page may supersede that exact
    # aligned prefix. Never merge individual records or validate pages
    # from different capture files together.
    pages = {}
    for pos in slots(mem, marker):
        pages.setdefault(pos//16384*16384, []).append(pos)
    complete = [mem[start:start+16384] for start, positions in pages.items()
                if len(positions) == 16384//ENTRY.size]
    for start, positions in pages.items():
        size = len(positions) * ENTRY.size
        if (size < 16384 and start+16384 <= len(mem)
                and positions[0] == start and positions[-1]+ENTRY.size == start+size
                and not any(mem[start+size:start+16384])):
            prefix = mem[start:start+size]
            if sum(page.startswith(prefix) for page in complete) == 1:
                continue
        yield from positions


def copy_entries(mem, frames, *, saved=None, tiles=None):
    """Join release selection to the successful primary present for that frame."""
    rows = {}
    magic = b"H4COPY01" if saved is None else b"H4COPY02"
    if tiles is not None:
        if tiles or saved is None or tiles is saved:
            raise ValueError("Expected separate tile and row counters")
        magic = b"H4COPY03"
    if saved:
        raise ValueError("Expected empty row history")
    for pos in history_slots(mem, magic):
        _, n, present, done, direct, fenced, layers, earlier = ENTRY.unpack_from(mem, pos)
        if tiles is not None:
            tiles[n], direct = divmod(direct, 4096)
            if not 0 <= tiles[n] <= (1814-48)*12 or (tiles[n] and direct != 1):
                raise ValueError("Invalid retained scroll tiles")
        if saved is not None:
            saved[n], direct = divmod(direct, 2)
            if not 0 <= saved[n] <= 1732 or (saved[n] and not direct):
                raise ValueError("Invalid retained scanlines")
        if (n not in frames or n in rows or frames[n][3:5] != (present, done)
                or direct not in (0, 1) or fenced not in (0, 1)
                or not 0 <= layers <= 1024 or earlier not in (0, layers)
                or (layers and not fenced) or (direct and frames[n][2])):
            raise ValueError("Invalid H4 input release record")
        rows[n] = (direct, fenced, layers, earlier)
    if rows.keys() != frames.keys() or not rows:
        raise ValueError("Incomplete H4 input release history")
    for n, (direct, fenced, _, earlier) in rows.items():
        if earlier and (not direct or not fenced or rows.get(n-1, ())[:2] != (1, 1)
                        or not 0 < frames[n-1][4] <= frames[n][3]):
            raise ValueError("Early release without consecutive copy presents")
    return rows


def still_report(saved, layers):
    """Require verified whole rows and a corresponding three-plane layout."""
    kept = {}
    for n, count in saved.items():
        if not count:
            continue
        route = screen_layout(sorted(layers.get(n, ())))
        if route not in ("premult_compact", "premult_expanded", "raised_premult"):
            raise ValueError(f"Unrelated layout for reused row at {n}")
        kept[n] = count
    if not kept:
        raise ValueError("No verified row reuse")
    return dict(frames=len(kept), rows=sum(kept.values()), max_rows=max(kept.values()))


def copy_report(rows, frames, history, tour, *, tiles=None, layers=None):
    """Count actual changed release fences across the six timed Settings swipes."""
    commits = {r[0]: r for r in history}
    if len(commits) != len(history):
        raise ValueError("Duplicate copy-release commit")
    counts = {}
    if tiles is not None:
        if layers is None or tiles.keys() != rows.keys():
            raise ValueError("Incomplete scroll tile history")
        for n, kept in tiles.items():
            if kept and (not rows[n][0] or not direct_layout(layers.get(n, ()))):
                raise ValueError("Unexpected screen for tile reuse")
    seen = set()
    for name in ("down", "up", "down2", "up2", "down3", "up3"):
        window = tour[name]["drm"]
        first, last = window["first_sequence"], window["last_sequence"]
        sample = []
        kept = []
        for seq in range(first, last+1, 2):
            stamp = commits[seq][2]
            order, = [i for i, frame in frames.items() if frame[3] <= stamp <= frame[4]]
            if order in seen or not rows[order][0]:
                raise ValueError("Missing distinct direct copy in swipe")
            seen.add(order)
            sample.append(rows[order])
            if tiles is not None:
                kept.append(tiles[order])
        changed = sum(r[3] != 0 for r in sample)
        if not changed or len(sample) != window["commits"]:
            raise ValueError("Unverified input release for " + name)
        counts[name] = dict(frames=len(sample), changed_frames=changed,
                            layers=sum(r[2] for r in sample), changed_layers=sum(r[3] for r in sample))
        if tiles is not None:
            if not sum(kept):
                raise ValueError("No verified tile reuse in " + name)
            counts[name].update(tiles=sum(kept), retained_frames=sum(v > 0 for v in kept))
    return counts


def layouts(mem):
    rows = {}
    for pos in history_slots(mem, b"H4LAYER1"):
        order, *fields = struct.unpack_from("<Q8I4i", mem, pos+8)
        rows.setdefault(order, []).append(tuple(fields))
    return rows


def direct_layout(rows):
    """Three untransformed DRM layers, full app and two premultiplied bars."""
    return sorted(rows) == [
        (z, (3 << 16) | 2, 1536, h, int.from_bytes(fmt, "little"), 6144, blend, 25, 0, y, 1536, y+h)
        for z, h, fmt, blend, y in ((0, 2048, b"XB24", 1, 0), (1, 48, b"AB24", 2, 0),
                                    (2, 234, b"AB24", 2, 1814))]


def screen_layout(rows):
    """Name only complete layouts with the recorded format, blend and geometry."""
    def plane(z, height, y=0, *, opaque=False, rgbx=False, wall=False):
        return (z, len(rows) << 16 | 2, 2160 if wall else 1536, height,
                int.from_bytes(b"XB24" if rgbx else b"AB24", "little"),
                8704 if wall else 6144, 1 if opaque else 2, 59 if wall else 25,
                0, y, 1536, 2048 if wall else y+height)

    order = sorted(rows)
    if len(order) in (3, 4, 5):
        z = 2 if len(order) == 5 else 1
        stack = [plane(0, 2400, wall=True)]
        if z == 2:
            stack.append(plane(1, 2048))
        stack.extend((plane(z, 48), plane(z+1, 2048)))
        if order == stack or (order[:-1] == stack and order[-1] in (
                plane(z+2, 234, 1814), plane(z+2, 252, 1796),
                (*plane(z+2, 252, 1814)[:-1], 2048))):
            return "shade_app" if z == 2 else "shade"
    if direct_layout(rows):
        return "compact"
    if order == [plane(0, 2048, opaque=True)]:
        return "fullscreen"
    if order == [plane(0, 2048, opaque=True, rgbx=True), plane(1, 48), plane(2, 268, 1780)]:
        return "expanded"
    if order == [plane(0, 2400, wall=True), plane(1, 2048), plane(2, 48), plane(3, 268, 1780)]:
        return "home"
    if order == [plane(0, 2400, wall=True), plane(1, 2048), plane(2, 48), plane(3, 234, 1814)]:
        return "home_compact"
    if len(order) == 4 and order[:3] == [plane(0, 2400, wall=True), plane(1, 2048), plane(2, 48)]:
        if order[3] == plane(3, 252, 1796):
            return "home_initial"
        for y in (1796, 1814):
            if order[3] == (*plane(3, 268, y)[:-1], 2048):
                return "home_clipped"
    if len(order) == 5 and len(order[2]) == 12 and 48 <= order[2][9] < 2048:
        top = order[2][9]
        ime = (*plane(2, 2000, top)[:-1], 2048)
        if order == [plane(0, 2400, wall=True), plane(1, 2048), ime, plane(3, 48),
                     plane(4, 268, 1780)]:
            return "keyboard" if top == 48 else "keyboard_slide"
    if order == [plane(0, 2400, wall=True), plane(1, 2048), plane(2, 48)]:
        return "wallpaper_status"
    if order == [plane(0, 2400, wall=True), plane(1, 2048), plane(2, 2048), plane(3, 48),
                 plane(4, 268, 1780)]:
        return "wallpaper_overlay"
    if len(order) in (5, 6) and len(order[2]) == 12:
        flags, x, y, right, bottom = order[2][7:]
        if (flags in (26, 27) and 0 <= x <= 192 and 0 <= y <= 256
                and right == 1536-x and bottom == 2048-y
                and abs(4*(right-x)-3*(bottom-y)) <= 7):
            rect = (flags, x, y, right, bottom)
            base = [plane(0, 2400, wall=True), plane(1, 2048)]
            if order == [*base, (*plane(2, 2048)[:7], *rect), plane(3, 48), plane(4, 268, 1780)]:
                return "scaled_launch"
            if (len(order) == 6 and len(order[3]) == 12 and order[3][7] in (26, 27)
                    and order == [*base, (*plane(2, 2048, rgbx=True)[:7], *rect),
                                  (*plane(3, 2048)[:7], order[3][7], *rect[1:]),
                                  plane(4, 48), plane(5, 268, 1780)]):
                return "restored_pair"
            if flags == 27 and order == [*base, (*plane(2, 2048, opaque=True, rgbx=True)[:7], *rect),
                                         (*plane(3, 2048)[:7], *rect), plane(4, 48), plane(5, 268, 1780)]:
                return "paired_launch"
    if order == [plane(0, 2048), plane(1, 48), plane(2, 234, 1780)]:
        return "raised_premult"
    if order == [plane(0, 2048, opaque=True, rgbx=True), plane(1, 48), plane(2, 234, 1780)]:
        return "raised_opaque"
    if len(order) == 4 and order[3] == plane(3, 234, 1780):
        for z in (1, 2):
            for flags in (24, 25):
                fg = (*plane(z, 2048)[:7], flags, 0, 0, 1536, 2048)
                if order == sorted([plane(0, 2048, opaque=True, rgbx=True), fg, plane(3-z, 48), order[3]]):
                    return "raised_taskbar"
    for height, suffix in ((234, "compact"), (268, "expanded")):
        y = 2048-height
        if order == [plane(0, 2048), plane(1, 48), plane(2, height, y)]:
            return "premult_" + suffix
        bottom = plane(0, 2048, opaque=True, rgbx=True)
        if order == [bottom, plane(1, 48), plane(2, 2048), plane(3, height, y)]:
            return "above_status_" + suffix
        if order == [bottom, plane(1, 2048), plane(2, 48), plane(3, height, y)]:
            return "below_status_" + suffix
        for z in (1, 2):
            # Bit zero records unit alpha. Only a full-size premultiplied
            # layer can use the new path. Transforms and scaling stay out.
            foreground = plane(z, 2048)
            fade = (*foreground[:7], 24, *foreground[8:])
            if order == sorted([bottom, fade, plane(3-z, 48), plane(3, height, y)]):
                return "fade_" + suffix
    return "other"


def restore_frames(records, commits, layers, data):
    """Measure paired restore work without treating a layer match as a direct present."""
    first, last = data["frames"][0][1], data["frames"][-1][1]
    seen = set()
    result = {"direct_ms": [], "client_ms": [], "all_client_frames": 0}
    expected = first
    for row in commits:
        if not first <= row[0] <= last:
            continue
        if (len(row) != 7 or row[0] != expected or row[1] != 0x31544b56
                or any(type(t) is not int or t <= 0 for t in row)
                or sorted(row[2:]) != list(row[2:])):
            raise ValueError("Invalid restore submission")
        expected += 2
        matches = [(k, r) for k, r in records.items() if r[3] <= row[2] <= r[4]]
        if len(matches) != 1:
            raise ValueError("Missing or ambiguous restore present")
        key, (start, end, target, present, _, _) = matches[0]
        if (key in seen or not 0 < start <= end <= present
                or (target and not end <= target <= present)):
            raise ValueError("Invalid restore interval")
        seen.add(key)
        result["all_client_frames"] += bool(target)
        if screen_layout(layers.get(key, [])) == "restored_pair":
            result["client_ms" if target else "direct_ms"].append(round((present-start)/1e6, 3))
    if expected != last + 2 or not seen:
        raise ValueError("Incomplete restore history")
    result["submissions"] = len(seen)
    return result


def shade_frames(records, commits, layers, boot, *, require_direct=True):
    """Join the visible swipe prompt and pre-Home shade stack to the actual presents."""
    locked, = [seq for t,seq in boot["frames"] if t == boot["locked"]]
    home, = [seq for t,seq in boot["frames"] if t == boot["home"]]
    if not 0 < locked < home:
        raise ValueError("Invalid keyguard sequence")
    intervals, seen, direct = [], set(), set()
    foreground = 0
    previous = 0
    for row in commits:
        if (len(row) != 7 or row[1] != 0x31544b56 or not previous < row[0]
                or row[0] % 2 or any(type(t) is not int or t <= 0 for t in row)
                or sorted(row[2:]) != list(row[2:])):
            raise ValueError("Invalid shade submission")
        previous = row[0]
        if row[0] >= home:
            break
        hits = [(k,v) for k,v in records.items() if v[3] <= row[2] <= v[4]]
        if len(hits) != 1:
            raise ValueError("Missing or ambiguous early present")
        key, (start,end,target,present,_,_) = hits[0]
        if (key in seen or not 0 < start <= end <= present or
                (target and not end <= target <= present)):
            raise ValueError("Invalid early presentation interval")
        seen.add(key)
        layout = screen_layout(layers.get(key, []))
        if layout not in ("shade", "shade_app"):
            continue
        intervals.append(present-start)
        if not target:
            direct.add(row[0])
            foreground += int(layout == "shade_app")
    if not intervals or (require_direct and (locked not in direct or len(direct) < 2)):
        raise ValueError("Missing direct composition of the visible lock prompt")
    return dict(samples=len(intervals), direct=len(direct), with_app=foreground,
                median_ms=round(statistics.median(intervals)/1e6, 2),
                total_ms=round(sum(intervals)/1e6, 2), worst_ms=round(max(intervals)/1e6, 2))


def launch_stages(start, samples):
    """Measure direct layer geometry on the input clock, independently of app readiness."""
    times = {}
    for stamp, route in sorted(samples):
        if stamp < start:
            raise ValueError("Launch sample before input")
        if route == "scaled_launch":
            times.setdefault("scale", stamp)
        elif route == "paired_launch" or route.startswith(("below_status_", "above_status_")):
            times.setdefault("stack", stamp)
        elif route.startswith("fade_"):
            times.setdefault("fade", stamp)
        elif route == "compact" and "fade" in times:
            times.setdefault("compact", stamp)
    result = {key: round((t-start)*1000, 2) for key,t in times.items()}
    if "stack" in times and "fade" in times and times["fade"] >= times["stack"]:
        result["stack_to_fade"] = round((times["fade"]-times["stack"])*1000, 2)
    return result


def launch_frames(records, commits, layers, data, *, require_scale=False):
    """Correlate direct composition with the drawer and three app gestures."""
    submissions = {row[0]: row for row in commits}
    if len(submissions) != len(commits):
        raise ValueError("Duplicate DRM submission")
    report = {}
    for index, (name, points, _) in enumerate(data["events"]):
        if name not in ("Apps", "Settings", "Files", "Clock"):
            continue
        if name in report:
            raise ValueError("Repeated launch")
        start = points[0][0]
        stop = start + (1.45 if name == "Apps" else 2.8)
        if index + 1 < len(data["events"]):
            # Never give a short launch credit for frames from the next input.
            stop = min(stop, data["events"][index+1][1][0][0])
        direct, client, costs, scaled = 0, 0, [], []
        paired, raised, durations, lifted, opaque = [], [], [], [], []
        samples = []
        for stamp, seq in data["frames"]:
            if not start <= stamp < stop:
                continue
            row = submissions.get(seq)
            if (not row or len(row) != 7 or row[1] != 0x31544b56
                    or row[2:] != sorted(row[2:]) or row[2] <= 0):
                raise ValueError("Invalid launch submission")
            # Some earlier presents have no associated DRM submission. Match
            # the submission timestamp within a unique present, never by index.
            matches = [(k, r) for k, r in records.items() if r[3] <= row[2] <= r[4]]
            if len(matches) != 1:
                raise ValueError("Non-unique launch presentation")
            order, (begin, end, target, present, _, _) = matches[0]
            if not 0 < begin <= end <= present or (target and not end <= target <= present):
                raise ValueError("Incomplete launch timing")
            durations.append(present-begin)
            if target:
                client += 1
                continue
            direct += 1
            route = screen_layout(layers.get(order, []))
            samples.append((stamp,route))
            if route == "scaled_launch":
                scaled.append(present-begin)
            if route == "paired_launch":
                paired.append(present-begin)
            if route == "raised_taskbar":
                raised.append(present-begin)
            if route == "raised_premult":
                lifted.append(present-begin)
            if route == "raised_opaque":
                opaque.append(present-begin)
            if (route in ("home_initial", "home_clipped") if name == "Apps" else route.startswith("fade_")):
                costs.append(present-begin)
        if not costs:
            raise ValueError("Missing direct launch path for " + name)
        report[name] = dict(direct=direct, client=client, new_path=len(costs),
                            new_median_ms=round(statistics.median(costs)/1e6, 2))
        if require_scale and name != "Apps":
            if not scaled:
                raise ValueError("Missing direct scaled launch for " + name)
            report[name].update(paired_frames=len(paired), raised_frames=len(raised),
                                opaque_frames=len(opaque),
                                opaque_max_ms=round(max(opaque, default=0)/1e6, 2),
                                lifted_frames=len(lifted),
                                lifted_max_ms=round(max(lifted, default=0)/1e6, 2),
                                over_budget=sum(t*60 > 10**9 for t in durations),
                                worst_ms=round(max(durations)/1e6, 2))
            report[name].update(scale_frames=len(scaled),
                                input_to_geometry_ms=launch_stages(start, samples),
                                scale_median_ms=round(statistics.median(scaled)/1e6, 2),
                                scale_max_ms=round(max(scaled)/1e6, 2))
    if set(report) != {"Apps", "Settings", "Files", "Clock"}:
        raise ValueError("Incomplete launch sample")
    return report


def routes(records, commits, layers, profile):
    """Join every frame of one complete timing ring to its DRM submission."""
    known = {"cached": {"compact"}, "bars": {"compact", "expanded", "fullscreen"},
             "home": {"compact", "expanded", "fullscreen", "home"}}
    # Intermediate layer order and the presence of a second foreground depend
    # on when the app submits its first frame. Check every order that appears.
    known["transitions"] = known["home"] | {"premult_expanded", "premult_compact",
        "wallpaper_status", "wallpaper_overlay", "above_status_compact",
        "below_status_compact", "above_status_expanded", "below_status_expanded"}
    known["keyboard"] = known["transitions"] | {"home_compact", "keyboard", "keyboard_slide"}
    known["probe690"] = known["keyboard"] | {"raised_opaque", "home_clipped"}
    if (profile not in known or not commits or len(commits) > 1024 or
            set(records) != set(range(1, len(commits)+1)) or set(records) != set(layers)):
        raise ValueError("Incomplete composer history")
    durations = {}
    direct = set()
    previous = 0
    for i, row in enumerate(commits, 1):
        start, end, target, present, done, _ = records[i]
        if (len(row) != 7 or row[0] != i*2 or row[1] != 0x31544b56
                or any(type(t) is not int or t <= 0 for t in row)
                or list(row[2:]) != sorted(row[2:])
                or not previous <= start <= end <= present <= row[2] <= done
                or start <= 0 or (target and not end <= target <= present)):
            raise ValueError(f"Invalid HWC to DRM timing at frame {i}")
        previous = done
        name = screen_layout(layers[i])
        if not target:
            if name not in known[profile]:
                raise ValueError(f"Unexpected direct composition at frame {i}")
            direct.add(name)
        label = name + ("_client" if target else "_direct")
        durations.setdefault(label, []).append(present-start)
    transition_tour = profile in ("transitions", "keyboard", "probe690")
    required = known["home"] | {"premult_expanded"} if transition_tour else known[profile]
    if not required.issubset(direct):
        raise ValueError("One or more expected direct paths were never exercised")
    if transition_tour and not any(k.startswith(("above_status_", "below_status_")) for k in direct):
        raise ValueError("No full-panel app overlay presented")
    return {key: dict(frames=len(ns), median_ms=round(statistics.median(ns)/1e6, 3))
            for key, ns in sorted(durations.items())}


def refresh_gaps(frames):
    """Compare requested and actual frame spacing on the fixed 60 Hz test display."""
    # An interval longer than 1.5 refresh periods is a long gap. A new
    # DRM commit can still carry identical pixels, so this complements
    # the preview content check rather than estimating the visible FPS.
    if len(frames) < 2 or any(request <= 0 for _, request, _ in frames):
        return None
    requested, actual = [], []
    for (a, want, flip), (b, next_want, next_flip) in zip(frames, frames[1:]):
        if b != a+2 or next_want <= want or next_flip <= flip:
            raise ValueError("Reordered 60 Hz presentation history")
        if next_want-want > 25_000_000:
            requested.append(b)
        if next_flip-flip > 25_000_000:
            actual.append(b)
    return dict(intervals=len(frames)-1, requested=requested, flip=actual,
                flip_only=sorted(set(actual)-set(requested)))


def frame_spacing(timeline, spans):
    """Compare target, validation, composition and actual flip for the same frame."""
    gaps = refresh_gaps(timeline)
    if gaps is None:
        return None
    if len(spans) != len(timeline):
        raise ValueError("Incomplete HWC spacing data")
    samples = []
    previous = None
    margin = []
    for (seq, target, flip), (key, begin, present, submit) in zip(timeline, spans):
        if key != seq or not 0 < begin <= present <= submit <= flip:
            raise ValueError("Conflicting frame spacing data")
        margin.append(target - submit)
        if previous is not None:
            old_target, old_begin, old_flip = previous
            if begin <= old_begin:
                raise ValueError("Reordered validation timestamps")
            if target-old_target > 25_000_000 or flip-old_flip > 25_000_000:
                def ms(value):
                    return round(value/1e6, 3)
                samples.append(dict(seq=seq, target_ms=ms(target-old_target),
                                    validation_ms=ms(begin-old_begin), flip_ms=ms(flip-old_flip),
                                    validation_over_25ms=begin-old_begin > 25_000_000,
                                    draw_ms=ms(present-begin), margin_ms=ms(target-submit)))
        previous = target, begin, flip
    return dict(gaps=samples, median_margin_ms=round(statistics.median(margin)/1e6, 3),
                submissions_past_target=sum(value < 0 for value in margin))


def match_swipe(records, commits, window, calls=None, layers=None):
    first, last = window["first_sequence"], window["last_sequence"]
    if (not 0 < first < last <= first + 4094 or first % 2 or last % 2
            or (last-first)//2+1 != window["commits"]):
        raise ValueError("Invalid swipe sequence")
    by_key = {row[0]: row for row in commits}
    if len(by_key) != len(commits):
        raise ValueError("Duplicate DRM commits")
    samples = []
    timeline, hwc_spans = [], []
    previous = None
    for key in range(first, last+1, 2):
        row = by_key.get(key)
        if (not row or len(row) != 7 or row[1] != 0x31544b56
                or any(type(t) is not int or t <= 0 for t in row) or row[2:] != sorted(row[2:])):
            raise ValueError("Missing or malformed DRM commit")
        submit = row[2]
        matches = [(k, values) for k, values in records.items() if values[3] <= submit <= values[4]]
        if len(matches) != 1:
            raise ValueError(f"Expected one HWC present around DRM sequence {key}")
        order, (start, end, target, present, done, requested) = matches[0]
        timeline.append((key, requested, row[6]))
        hwc_spans.append((key, start, present, submit))
        if not 0 < start <= end <= present <= submit <= done:
            raise ValueError("Incomplete presentation timeline")
        sample = dict(validation=end-start, present_to_submit=submit-present, submit_to_return=done-submit)
        if layers is not None:
            if target or not direct_layout(layers.get(order, [])):
                raise ValueError(f"Missing direct three-layer presentation at {key}")
            sample["validate_to_present"] = present-end
            # Measure the whole CPU composition path on the guest clock.
            # The end of validation alone omits work done by the backend.
            sample["start_to_present"] = present-start
            sample["start_to_flip"] = row[6]-start
            sample["submit_to_flip"] = row[6]-submit
        else:
            if not end <= target <= present:
                raise ValueError("Incomplete client target timeline")
            sample.update(wait_for_target=target-end, target_to_present=present-target)
        if calls is not None:
            # CLOCK_BOOTTIME matches CLOCK_MONOTONIC only for a guest that
            # has never suspended. The timed tour starts with a cold guest.
            spans = [(a*1000, b*1000, cpu*1000, label) for a, b, cpu, label in calls
                     if a*1000 < target and b*1000 > end]
            for name in ("execute", "sync", "fence"):
                selected = [row for row in spans if row[3] == name]
                if (len(selected) != 1 or selected[0][0] < end or selected[0][1] > target):
                    raise ValueError("Expected one complete " + name + " call inside every target wait")
                a, b, cpu, _ = selected[0]
                sample[name] = b-a
                sample[name+"_thread_cpu"] = cpu
            cursor = end
            covered = 0
            for a, b, _, _ in sorted(spans):
                covered += max(0, min(b, target)-max(cursor, a))
                cursor = max(cursor, b)
            sample["all_calls_union"] = covered
        if previous:
            seq, prev_submit, prev_flip, prev_done = previous
            if order != seq+1 or prev_done > start or submit <= prev_submit:
                raise ValueError("Mismatched HWC and DRM sequence")
            sample.update(flip_to_validate=start-prev_flip, interval=submit-prev_submit)
        samples.append(sample)
        previous = order, submit, row[6], done
    intervals = [s["interval"] for s in samples[1:]]
    if round(statistics.median(intervals)/1e6, 3) != window["ms"]["submit_interval"]["median"]:
        raise ValueError("Submission interval disagrees with tour")
    return dict(commits=len(samples), refresh_gaps=refresh_gaps(timeline),
                spacing=frame_spacing(timeline, hwc_spans), median_ms={
        k: round(statistics.median(s[k] for s in samples if k in s)/1e6, 3) for k in samples[-1]})


def audit(path, folder, driver=False, direct=False, *, include_tour=False, profile=None):
    if (path.name != "ram" or path.resolve(strict=True) != path or path.parent.parent != Path("/dev/shm")
            or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", path.parent.name)
            or (path.parent / "state.sock").exists()):
        raise ValueError("Expected stopped private H4 VM memory")
    nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
    with nav["guest_memory"](path.parent) as mem:
        data = entries(mem)
        calls, incomplete = renderer_calls(mem) if driver else (None, 0)
        layers = layouts(mem) if direct else None
    tour = runpy.run_path(str(HERE / "audit-h4-tour.py"))
    # Recheck raw pixels, guest sample times and uncaptured commits.
    result = tour["audit"](folder)
    commits = json.loads((folder / "commits.json").read_text())
    if any(row["black_frames"] for row in result.values()):
        raise ValueError("Black preview during navigation")
    report = {key: match_swipe(data, commits, row["drm"], calls, layers)
              for key, row in result.items() if key.startswith(("down", "up"))}
    if direct:
        report["direct"] = True
        if profile:
            report["routes"] = routes(data, commits, layers, profile)
    elif profile:
        raise ValueError("Route checks require direct composition")
    if driver:
        report.update(retained_slow_calls=len(calls), incomplete_records=incomplete)
    return (result, report) if include_tour else report


if __name__ == "__main__":
    import os
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("ram", type=Path)
    args.add_argument("tour", type=Path)
    args.add_argument("--routes", choices=("cached", "bars", "home", "transitions", "keyboard", "probe690"))
    mode = args.add_mutually_exclusive_group()
    mode.add_argument("--driver", action="store_true", help="Require SwiftShader timings on an unsuspended guest")
    mode.add_argument("--direct", action="store_true", help="Require direct composition of every swipe frame")
    parsed = args.parse_args()
    for var in list(os.environ):
        if var.startswith("J72T_VM_"):
            del os.environ[var]
    for name in ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "PANEL_TIMING", "CLOCK_CANVAS"):
        os.environ["J72T_VM_"+name] = "1"
    if parsed.routes in ("home", "transitions", "keyboard", "probe690"):
        os.environ["J72T_VM_HOME_COMPOSER"] = "1"
    print(json.dumps(audit(parsed.ram.absolute(), parsed.tour, parsed.driver, parsed.direct,
                           profile=parsed.routes), indent=2))
