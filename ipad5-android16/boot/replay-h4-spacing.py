"""Recompute Settings cadence from retained J72t KVM logs, independently of video pacing."""
import argparse
import json
from pathlib import Path
import runpy
import statistics
import zipfile

HERE = Path(__file__).resolve().parent
composer = runpy.run_path(str(HERE / "audit-h4-composer.py"))
tour = runpy.run_path(str(HERE / "audit-h4-tour.py"))
cold = runpy.run_path(str(HERE / "verify-h4-cold-tour.py"))
KEYS = ("down", "up", "down2", "up2", "down3", "up3")


def swipes(data, history, recorded, frames):
    """Rejoin each direct frame to the unique presentation containing its DRM submit."""
    if (data.get("scroll_pairs") != 3 or data.get("quick_contacts") is not True
            or tuple(k for k in recorded if k.startswith(("down", "up"))) != KEYS):
        raise ValueError("Expected the six-swipe short contact route")
    records, layers, ids = {}, {}, {}
    for seq, order, *values, _, planes in frames:
        if (seq in ids or order in records or len(values) != 6 or
                any(type(t) is not int for t in (seq, order, *values))):
            raise ValueError("Duplicate or malformed frame")
        records[order] = values
        layers[order] = [tuple(row) for row in planes]
        ids[seq] = order
    index = {seq: i for i, (_, seq) in enumerate(data["frames"])}
    if len(index) != len(data["frames"]):
        raise ValueError("Duplicate preview")
    commits = {row[0]: row for row in history}
    result = {}
    end = 0
    for key in KEYS:
        row = recorded[key]
        window = row["drm"]
        first, last = window["first_sequence"], window["last_sequence"]
        if (not end < first < last or first not in index or last not in index or
                row["missed_captures"] or row["black_frames"] or row["changes"] < 3 or
                index[last] - index[first] != (last-first)//2):
            raise ValueError("Incomplete or overlapping scroll windows")
        end = last
        measured = tour["commit_profile"](history, data["frames"], data["guest_ns"],
                                          index[first], index[last])
        if any(window.get(k) != v for k, v in measured.items()):
            raise ValueError("DRM times differ from tour")
        for seq in range(first, last+1, 2):
            if seq not in ids:
                raise ValueError("Missing swipe frame")
            _, _, _, start, done, _ = records[ids[seq]]
            if not start <= commits[seq][2] <= done:
                raise ValueError("Wrong presentation for swipe frame")
        match = composer["match_swipe"](records, history, window, layers=layers)
        if match["spacing"] is None:
            raise ValueError("No requested presentation times")
        result[key] = match
    return result


def launch_cost(data, history, audit, frames, saved, *, scaled_only=False):
    """Measure direct launch frames on complete tap-to-layout intervals."""
    if data.get("rapid") is not True or data.get("short_trace"):
        raise ValueError("Expected rapid comparison")
    by_id = {row[0]: row for row in frames}
    commits = {row[0]: row for row in history}
    if len(by_id) != len(frames) or len(commits) != len(history):
        raise ValueError("Duplicate presentation")
    seen = set()
    result = {}
    for app in ("Settings", "Files", "Clock"):
        i, = [i for i,e in enumerate(data["events"]) if e[0] == app]
        start = data["events"][i][1][0][0]
        end = start + audit[app.lower()]["first_ms"]/1000 + .000051
        if not start < end < data["events"][i+1][1][0][0]:
            raise ValueError("Unexpected first layout time")
        seqs = [seq for t,seq in data["frames"] if start <= t <= end]
        prev = max(seq for t,seq in data["frames"] if t < start)
        if not seqs or any(s != prev+2*(index+1) for index,s in enumerate(seqs)):
            result[app] = None
            continue
        elapsed = []
        # Layer flag bit zero is exact unit plane alpha. Non-unit can
        # still round to 255 in the painter. This measures the whole
        # class of submissions and never infers a per-pixel fast path.
        scaled = {"unit": [], "non_unit": []}
        kept = 0
        for seq in seqs:
            _, order, begin, finish, client, present, done, _, layout, layers = by_id[seq]
            if (order in seen or not present <= commits[seq][2] <= done
                    or composer["screen_layout"]([tuple(row) for row in layers]) != layout):
                raise ValueError("Mismatched launch presentation")
            seen.add(order)
            if layout != ("scaled_launch" if scaled_only else "premult_expanded"):
                continue
            count = saved[str(order)] if saved is not None else 0
            if (type(count) is not int or not 0 <= count <= 1732
                    or client or not 0 < begin <= finish <= present):
                raise ValueError("Invalid direct launch timing")
            if layout == "scaled_launch":
                if count:
                    raise ValueError("Unexpected row reuse during scaled launch")
                flags = sorted(layers)[2][7]
                scaled["unit" if flags & 1 else "non_unit"].append(present-begin)
                continue
            elapsed.append(present-begin)
            kept += count
        if scaled_only:
            if not any(scaled.values()):
                raise ValueError("No scaled frames during " + app)
            result[app] = dict(scaled_validate_to_present_ns=scaled)
        else:
            if not elapsed:
                raise ValueError("No comparable frames during " + app)
            result[app] = dict(frames=len(elapsed), retained_rows=kept, validate_to_present_ns=elapsed)
    return result


def panel_cost(recorded, frames, tiles=None, saved=None, copies=None):
    """Measure the timed Settings panels only, independent of video buffering."""
    indexed = {r[0]: r for r in frames}
    elapsed, kept, seen = [], [], set()
    if tiles is not None and (saved is None or copies is None or
                              set(tiles) != set(saved) or set(saved) != set(copies)):
        raise ValueError("Incomplete tile history")
    for label in KEYS:
        window = recorded[label]["drm"]
        selected = list(range(window["first_sequence"], window["last_sequence"]+1, 2))
        if len(selected) != window["commits"] or not selected:
            raise ValueError("Incomplete panel window")
        for seq in selected:
            _, n, begin, end, client, present, done, _, layout, planes = indexed[seq]
            if (n in seen or layout != "compact" or not composer["direct_layout"](
                    [tuple(x) for x in planes]) or client or not 0 < begin <= end <= present <= done):
                raise ValueError("Unexpected scrolling panel")
            seen.add(n)
            elapsed.append(present-begin)
            if tiles is not None:
                key = str(n)
                count = tiles.get(key)
                if (type(count) is not int or not 0 <= count <= 21192 or saved[key]
                        or copies[key][:2] != [1,1] or copies[key][2:] != [3,3]):
                    raise ValueError("Inconsistent direct scroll evidence")
                kept.append(count)
        if tiles is not None and not any(kept[-len(selected):]):
            raise ValueError("Missing tile reuse in " + label)
    return dict(frames=len(elapsed), retained_tiles=sum(kept) if kept else None,
                retained_frames=sum(n > 0 for n in kept) if kept else None,
                validate_to_present_ns=elapsed)


def replay(path, *, launches=False, panels=False, scaled=False):
    if sum((launches, panels, scaled)) > 1:
        raise ValueError("Choose one timing interval")
    with zipfile.ZipFile(path) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate archive member")
        def read(name):
            return json.loads(z.read(name))
        boot = read("tour.json")
        data = read("tour/tour.json")
        history = read("tour/commits.json")
        recorded = read("tour-audit.log")
        layers = read("frames"+boot["trial"]+".log")
        if panels:
            if boot["trial"] not in ("697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") or data.get("rapid") is not True:
                raise ValueError("Expected a rapid 697, 698, 699, 700, 701, 702, 703, 704, 705, 707, 709, 710, 711, 712, 714 or 715 tour")
            counters = []
            if boot["trial"] in ("699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
                counters = [read(n) for n in ("scroll-tiles.json", "still-rows.json", "copy-release.json")]
        if launches or scaled:
            if boot["trial"] not in ("696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
                raise ValueError("Expected 696, 697, 698, 699, 700, 701, 702, 703, 704, 705, 707, 709, 710, 711, 712, 714 or 715")
            saved = read("still-rows.json") if boot["trial"] in ("697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") else None
    cold["link_frames"](boot, data, history)
    results = swipes(data, history, recorded, layers)
    if panels:
        return dict(archive=path.name, trial=boot["trial"], panels=panel_cost(recorded, layers, *counters))
    gaps = [item["refresh_gaps"] for item in results.values()]
    details = [g for item in results.values() for g in item["spacing"]["gaps"]]
    if launches or scaled:
        return dict(archive=path.name,trial=boot["trial"],
                    launches=launch_cost(data,history,recorded,layers,saved,scaled_only=scaled))
    return dict(archive=path.name, trial=boot["trial"], intervals=sum(g["intervals"] for g in gaps),
                long_request=sum(len(g["requested"]) for g in gaps),
                long_flip=sum(len(g["flip"]) for g in gaps),
                flip_only=sum(len(g["flip_only"]) for g in gaps),
                late_submits=sum(r["spacing"]["submissions_past_target"] for r in results.values()),
                validation_over_25ms=sum(d["validation_over_25ms"] for d in details),
                median_swipe_margin_ms=round(statistics.median(
                    item["spacing"]["median_margin_ms"] for item in results.values()), 3),
                direct_ms={key: {name: item["median_ms"][name] for name in
                                 ("start_to_present", "present_to_submit", "submit_to_flip", "start_to_flip")}
                           for key, item in results.items()},
                swipes={k: v["spacing"] for k, v in results.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    report = parser.add_mutually_exclusive_group()
    report.add_argument("--panels", action="store_true", help="Report Settings frame costs and tile counts")
    report.add_argument("--launches", action="store_true", help="Report expanded launch frame costs")
    report.add_argument("--scaled", action="store_true", help="Report scaled launch costs by plane alpha")
    args = parser.parse_args()
    print(json.dumps([replay(path,launches=args.launches,panels=args.panels,scaled=args.scaled) for path in args.logs], indent=2))
