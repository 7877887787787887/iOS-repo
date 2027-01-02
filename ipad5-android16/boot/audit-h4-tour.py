"""Audit raw reduced-motion H4 tour previews before encoding or touch overlays."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import runpy
import statistics

here = Path(__file__).resolve().parent
checks = runpy.run_path(str(here / "h4-input-check.py"))
recorder = runpy.run_path(str(here / "record-h4-tour.py"))
tour = recorder["TOUR"]
size = 384 * 512 * 3


def black(rgb):
    # Allow for persistent taskbar and status icons and black-edge noise.
    # Count dark channel bytes over the central 420 rows. DeskClock blue
    # (#1a237e) and the Home wallpaper must not count as black.
    body = rgb[40*1152:460*1152]
    return body.translate(DARK).count(1) >= len(body) * .99


DARK = bytes(int(i < 16) for i in range(256))


def timings(data, *, stock_drawer=False, settings_x=168):
    frames, events, duration = data["frames"], data["events"], data["duration"]
    route = recorder["scroll_route"](data.get("scroll_pairs", 1))
    rapid = data.get("rapid", False)
    if type(rapid) is not bool:
        raise ValueError("Invalid rapid mode")
    trace = data.get("short_trace", False)
    if type(trace) is not bool or (trace and (rapid or len(data.get("timeline", [])) != 6)):
        raise ValueError("Expected six short trace snapshots and a separate rapid run")
    settled = data.get("settled_trace", False)
    if type(settled) is not bool or (settled and not trace):
        raise ValueError("Invalid settled trace mode")
    late_scan = data.get("late_scan", False)
    if type(late_scan) is not bool or (late_scan and not settled):
        raise ValueError("Invalid scan schedule")
    if rapid or trace:
        if not stock_drawer or data.get("quick_contacts") is not True or data.get("scroll_pairs") != 3:
            raise ValueError("Incomplete rapid input route")
        route = recorder["rapid_route"](trace=trace, settled=settled, late_scan=late_scan)
    if stock_drawer:
        if settings_x not in (118, 168):
            raise ValueError("Unexpected Settings column")
        route[1] = ("Settings", settings_x, *route[1][2:])
    retry = stock_drawer and len(events) > 1 and events[1][0] == "Retry apps"
    if len(events) == len(route) + 1 + int(retry):
        route = route[:2] + [recorder["TIP_TAP"]] + route[2:]
    if retry:
        route.insert(1, recorder["RETRY_APPS"])
    if (data.get("incomplete") or not 2 <= len(frames) <= 1600 or not 0 < duration < 59 or len(events) != len(route)
            or not all(0 <= t < duration and type(k) is int and k > 0 and not k % 2 for t, k in frames)
            or not all(a < b and u < v for (a, u), (b, v) in zip(frames, frames[1:]))):
        raise ValueError("Incomplete preview timeline")
    if "guest_ns" in data:
        stamps = data["guest_ns"]
        if (not isinstance(stamps, list) or len(stamps) != len(frames)
                or any(type(t) is not int or t <= 0 for t in stamps)
                or any(a >= b for a, b in zip(stamps, stamps[1:]))):
            raise ValueError("Invalid guest commit timestamps")
    times = [frames[0][0]]
    prev = times[0]
    for (label, points, up), (name, x, y, end, hold, _) in zip(events, route):
        count = len(points) - 1
        if (label != name or count not in ((0,) if y == end else (12, recorder["moves"](y, end, hold)))
                or not prev < points[0][0] <= points[-1][0] < up < duration):
            raise ValueError("Unexpected gesture order")
        for i, (stamp, px, py) in enumerate(points):
            if (px != x or py != round(y + (end-y)*i/max(count, 1))
                    or (i and stamp <= points[i-1][0])):
                raise ValueError("Unexpected touch path")
        times.append(points[0][0])
        prev = up
    if rapid or trace:
        # Reject unplanned retries, taskbar tips or long pauses as rapid runs.
        if retry or len(events) != 13:
            raise ValueError("Rapid navigation was interrupted")
        for gesture, start, stop, event in zip(route[:-1], times[1:-1], times[2:], events[:-1], strict=True):
            hold, gap = gesture[-2:]
            if not (hold-.002 <= event[2]-start < hold+.075 and gap-.002 <= stop-start < gap+.075):
                raise ValueError("Unexpected rapid gesture timing")
        if not .038 <= events[-1][2]-times[-1] < .115:
            raise ValueError("Unexpected last tap duration")
    return times + [duration]


def commit_profile(rows, frames, stamps, first, last, switches=None):
    """Match the captured content interval to the guest's DRM commit records."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= 2048:
        raise ValueError("Invalid VKMS history size")
    history = {}
    for row in rows:
        if (not isinstance(row, list) or len(row) != 7 or any(type(n) is not int or n <= 0 for n in row)
                or row[0] % 2 or row[0] in history or row[1] != 0x31544b56
                or row[2:] != sorted(row[2:])):
            raise ValueError("Invalid VKMS history entry")
        history[row[0]] = row[2:]
    start, end = frames[first][1], frames[last][1]
    keys = range(start, end+1, 2)
    if not all(k in history for k in keys):
        raise ValueError("Incomplete DRM timing for swipe")
    for i in range(first, last+1):
        if history[frames[i][1]][2] != stamps[i]:
            raise ValueError("Mismatched DRM sample time")
    actual = [history[k] for k in keys]
    if any(a[0] >= b[0] or a[2] >= b[2] for a, b in zip(actual, actual[1:])):
        raise ValueError("Reordered DRM commits")

    def summary(values):
        return dict(median=round(statistics.median(values) / 1e6, 3),
                    maximum=round(max(values) / 1e6, 3))

    stages = ("submit_to_tail", "planes", "preview_copy", "finish_and_wait")
    result = {key: summary([row[i+1] - row[i] for row in actual]) for i, key in enumerate(stages)}
    result["submit_interval"] = summary([b[0]-a[0] for a, b in zip(actual, actual[1:])])
    result["submit_to_flip"] = summary([row[4]-row[0] for row in actual])
    # A negative value indicates overlap with the previous flip wait.
    result["after_flip_to_submit"] = summary([b[0]-a[4] for a, b in zip(actual, actual[1:])])
    report = dict(commits=len(actual), ms=result, first_sequence=start, last_sequence=end)
    if switches is None:
        return report
    if not isinstance(switches, list) or not 1 <= len(switches) <= 2048:
        raise ValueError("Invalid switch history size")
    events = {}
    for row in switches:
        if (not isinstance(row, list) or len(row) != 5
                or any(type(n) is not int or n < 0 for n in row)
                or not row[0] or row[0] % 2 or row[0] in events or row[3] != 0x31574b56
                or any(n >= 2**32 for n in row[:3]) or row[4] >= 2**64):
            raise ValueError("Invalid switch entry")
        events[row[0]] = row
    if not all(k in events for k in keys):
        raise ValueError("Incomplete scheduler timing for swipe")
    interrupted = {k for k in keys if events[k][1] or events[k][2]}
    captured = {frames[i][1] for i in range(first, last+1)}
    report["scheduler"] = dict(
        voluntary=sum(events[k][1] for k in keys),
        involuntary=sum(events[k][2] for k in keys),
        run_delay_ns=sum(events[k][4] for k in keys),
        interrupted=len(interrupted),
        missed_interrupted=sorted(interrupted - captured),
        missed_uninterrupted=sorted(set(keys) - interrupted - captured))
    for name, group in (("interrupted", interrupted), ("uninterrupted", set(keys) - interrupted)):
        elapsed = [history[k][3] - history[k][2] for k in group]
        report["scheduler"][name + "_copy_ms"] = summary(elapsed) if elapsed else None
    return report


def stock_apps(fmt, rgb, settings_x=168):
    if fmt != "AR24" or len(rgb) != size or checks["vk"]["striped_frame"](rgb):
        return False
    try:
        return recorder["stock_settings_x"](rgb) == settings_x
    except ValueError:
        return False


def stock_downloads(fmt, rgb):
    # Include the lower background reached by the wired charging ripple.
    # Exclude the status and navigation bars, which animate independently.
    return (checks["downloads"](fmt, rgb)
            and hashlib.sha256(rgb[13*1152:484*1152]).hexdigest() ==
            "5541aa53a34546219e5ec3765d72db685964cf692082a77a0665056e93987bdc")


def settled_files(samples, stop):
    """Report any interruptions after first paint and require a stable final view."""
    first = changed = recovered = None
    breaks = 0
    longest = 0.
    for stamp, matches in samples:
        if matches:
            if first is None:
                first = recovered = stamp
            if changed is not None:
                longest = max(longest, stamp - changed)
                changed = None
                recovered = stamp
        elif first is not None and changed is None:
            changed = stamp
            breaks += 1
    if recovered is None or changed is not None or stop - recovered < .5:
        raise ValueError("Downloads did not settle before leaving Files")
    return dict(interruptions=breaks, longest_interruption_ms=round(longest * 1000, 1),
                stable_before_exit_ms=round((stop - recovered) * 1000, 1))


def audit(folder, *, stock_drawer=False):
    data = json.loads((folder / "tour.json").read_text())
    if data.get("incomplete") or len(data["events"]) < 3:
        raise ValueError("Incomplete navigation recording")
    retry = stock_drawer and data["events"][1][0] == "Retry apps"
    settings_x = data["events"][2 if retry else 1][1][0][1] if stock_drawer else 168
    times = timings(data, stock_drawer=stock_drawer, settings_x=settings_x)
    trace = folder / "commits.json"
    history = None
    if trace.exists() or trace.is_symlink() or os.getenv("J72T_VM_PANEL_TIMING") == "1":
        if (trace.is_symlink() or not trace.is_file() or trace.stat().st_size > 512*1024
                or "guest_ns" not in data):
            raise ValueError("Missing or invalid DRM timing file")
        history = json.loads(trace.read_text())
        if not isinstance(history, list):
            raise ValueError("Invalid VKMS timing file")
    frames = data["frames"]
    switches = None
    events = folder / "switches.json"
    if events.exists() or events.is_symlink() or os.getenv("J72T_VM_PREFETCH") == "1":
        if (history is None or events.is_symlink() or not events.is_file()
                or events.stat().st_size > 256*1024):
            raise ValueError("Missing or invalid scheduler trace")
        switches = json.loads(events.read_text())
        if not isinstance(switches, list) or not switches:
            raise ValueError("Missing scheduler data")
    home = checks["vk"]["launcher_sample"]
    settings = checks["settings_uncovered"]
    # Trial 648 handles the initial taskbar directly. Earlier keyguard
    # builds switch from Canvas to the H4 raster on returning from apps.
    def returned(fmt, rgb):
        return home(fmt, rgb, after_stock_app=True)

    back = returned if stock_drawer else home
    def drawer(fmt, rgb):
        return stock_apps(fmt, rgb, settings_x)

    tests = [home, drawer if stock_drawer else checks["drawer"], settings, None, settings, back,
             stock_downloads if stock_drawer else checks["downloads"], back, checks["clock"], back]
    names = ["start", "drawer", "settings", "down", "up", "home1", "files", "home2", "clock", "home3"]
    pairs = data.get("scroll_pairs", 1)
    for index in range(2, pairs + 1):
        offset = 2 * index + 1
        names[offset:offset] = [f"down{index}", f"up{index}"]
        tests[offset:offset] = [None, settings]
    if len(data["events"]) == len(names) + int(retry):
        names.insert(2, "tutorial")
        tests.insert(2, lambda fmt, rgb: checks["settings"](fmt, rgb) and recorder["taskbar_tip"](rgb))
    if retry:
        names.insert(1, "retry_home")
        tests.insert(1, home)
    cursor = 0
    summary = {}
    for label, test, start, stop in zip(names, tests, times[:-1], times[1:], strict=True):
        name = label.rstrip("23") if label.startswith(("down", "up")) else label
        first = None
        last = False
        content = set()
        changes = []
        indices = []
        previous = initial if name == "down" else (bottom if name == "up" else None)
        dark = count = 0
        file_samples = []
        while cursor < len(frames) and frames[cursor][0] < stop:
            t, seq = frames[cursor]
            path = folder / f"{seq}.rgb"
            if not path.is_file() or path.is_symlink() or path.stat().st_size != size:
                raise ValueError("Invalid preview")
            rgb = path.read_bytes()
            cursor += 1
            if len(rgb) != size:
                raise ValueError("Short preview")
            blank = black(rgb)
            if blank:
                count += 1
                dark += (frames[cursor][0] if cursor < len(frames) else stop) - t
            if name in ("down", "up"):
                key = hashlib.sha256(rgb[60*1152:446*1152]).digest()
                content.add(key)
                if key != previous:
                    indices.append(cursor - 1)
                    changes.append(t)
                    previous = key
            if test:
                last = not blank and test("AR24", rgb)
                if name == "files" and stock_drawer:
                    file_samples.append((t, last))
                if last and first is None:
                    first = t
            else:
                last = not settings("AR24", rgb) and not blank
        if name == "retry_home" and cursor and frames[cursor-1][0] < start:
            # No new display commit during the entire first attempt.
            last = home("AR24", rgb)
            first = start
        if not last or (test and first is None):
            raise ValueError("Missing final screen for " + name)
        row = {"black_ms": round(dark * 1000, 1), "black_frames": count}
        if file_samples:
            row.update(settled_files(file_samples, stop))
        if first is not None:
            row["first_ms"] = round((first-start)*1000, 1)
        if name == "settings":
            initial = hashlib.sha256(rgb[60*1152:446*1152]).digest()
        if name in ("down", "up"):
            if len(content) < 3 or (initial == key) != (name == "up"):
                raise ValueError("Unconfirmed scroll and return")
            if name == "down":
                bottom = key
            row["distinct_content"] = len(content)
            row["changes"] = len(changes)
            row["first_change_ms"] = round((changes[0] - start) * 1000, 1)
            row["longest_change_gap_ms"] = round(max(b - a for a, b in zip(changes, changes[1:])) * 1000, 1)
            row["motion_span_ms"] = round((changes[-1] - changes[0]) * 1000, 1)
            a, b = indices[0], indices[-1]
            row["missed_captures"] = (frames[b][1] - frames[a][1]) // 2 - (b - a)
            if "guest_ns" in data:
                stamps = data["guest_ns"]
                if history is not None:
                    row["drm"] = commit_profile(history, frames, stamps, a, b, switches)
                span = stamps[b] - stamps[a]
                row["guest_motion_ms"] = round(span / 1e6, 1)
                # Never count a missed capture as an observed content change.
                row["guest_changes_per_s"] = round((len(indices) - 1) * 1e9 / span, 2)
                gaps = [(stamps[j] - stamps[i]) / 1e6 for i, j in zip(indices, indices[1:])
                        if frames[j][1] - frames[i][1] == 2 * (j - i)]
                row["max_gap_without_capture_loss_ms"] = round(max(gaps), 2) if gaps else None
        summary[label] = row
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--require-clear", action="store_true")
    parser.add_argument("--clock-canvas", action="store_true")
    parser.add_argument("--home-composer", action="store_true")
    parser.add_argument("--launch-composer", action="store_true", help="Trials 648 through 652, 654, 656, 658, 659, 660, 661, 662, 664, 665, 667, 668, 669, 670, 671, 673, 675, 676, 677, 678, 679, 681, 683, 685, 686, 687, 688, 691, 693, 695, 696, 697, 698, 699, 700, 701, 702, 703, 704, 705, 707, 709, 710, 711, 712, 714 and 715 direct initial taskbar")
    parser.add_argument("--stock-drawer", action="store_true", help="Check the trial 635 drawer and Settings tap")
    args = parser.parse_args()
    if args.home_composer and args.stock_drawer:
        parser.error("The stock drawer requires canvas on the first Home frame")
    if args.launch_composer and (not args.stock_drawer or args.home_composer or
            json.loads((args.folder.parent/"tour.json").read_text()).get("trial") not in ("648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715")):
        parser.error("Expected trial 648, 649, 650, 651, 652, 654, 656, 658, 659, 660, 661, 662, 664, 665, 667, 668, 669, 670, 671, 673, 675, 676, 677, 678, 679, 681, 683, 685, 686, 687, 688, 691, 693, 695, 696, 697, 698, 699, 700, 701, 702, 703, 704, 705, 707, 709, 710, 711, 712, 714 or 715 with the stock drawer")
    require_switches = os.getenv("J72T_VM_PREFETCH") == "1"
    require_timing = os.getenv("J72T_VM_PANEL_TIMING") == "1"
    for k in list(os.environ):
        if k.startswith("J72T_VM_"):
            del os.environ[k]
    os.environ.update(J72T_VM_TABLET_STYLE="1", J72T_VM_LAUNCHER_CANVAS="1", J72T_VM_APP_CANVAS="1")
    if args.home_composer or args.launch_composer:
        os.environ["J72T_VM_HOME_COMPOSER"] = "1"
    if require_switches:
        os.environ["J72T_VM_PREFETCH"] = "1"
    if require_timing or require_switches:
        os.environ["J72T_VM_PANEL_TIMING"] = "1"
    if args.clock_canvas:
        os.environ["J72T_VM_CLOCK_CANVAS"] = "1"
    result = audit(args.folder, stock_drawer=args.stock_drawer)
    print(json.dumps(result, indent=2))
    if args.require_clear and any(row["black_frames"] for row in result.values()):
        raise SystemExit("Black preview during navigation")
