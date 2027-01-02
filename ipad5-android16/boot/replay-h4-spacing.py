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


def replay(path):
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
    cold["link_frames"](boot, data, history)
    results = swipes(data, history, recorded, layers)
    gaps = [item["refresh_gaps"] for item in results.values()]
    details = [g for item in results.values() for g in item["spacing"]["gaps"]]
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
    args = parser.parse_args()
    print(json.dumps([replay(path) for path in args.logs], indent=2))
