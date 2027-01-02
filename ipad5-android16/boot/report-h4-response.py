"""Join the VM tap, drag and display observations without reading the guest again."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import runpy
import statistics
import zipfile

spacing = runpy.run_path(str(Path(__file__).with_name("replay-h4-spacing.py")))
APPS = ("Settings", "Files", "Clock")


def icon(tour, app, response):
    """Require the same frame, time and contiguous captures back to contact."""
    i, = [i for i, event in enumerate(tour["events"]) if event[0] == app]
    contact = tour["events"][i][1][0][0]
    end = tour["events"][i+1][1][0][0]
    before = max(k for t, k in tour["frames"] if t < contact)
    seen = before
    for t, seq in tour["frames"]:
        if contact <= t < end:
            if seq != seen + 2:
                raise ValueError("Missing sample before icon feedback")
            seen = seq
            if seq == response["seq"]:
                ms = round(1000*(t-contact), 3)
                if ms != response["contact_to_preview_ms"]:
                    raise ValueError("Icon timing mismatch")
                return ms
    raise ValueError("No icon response in this tap window")


def history(lines):
    prefix = "PASS standard KVM tour "
    clock = "VM boot timing "
    timing, = [json.loads(line[len(clock):]) for line in lines if line.startswith(clock)]
    passed = [json.loads(line[len(prefix):]) for line in lines if line.startswith(prefix)]
    fields = ("boot_s", "home_s", "focus_s", "drawer_s")
    times = [timing[key] for key in fields]
    if (not 0 < times[0] <= times[1] <= times[2] <= times[3] or not math.isfinite(times[-1])
            or len(passed) > 1 or passed and (
                not lines[-1].startswith(prefix) or any(passed[0].get(k) != timing[k] for k in fields))):
        raise ValueError("Conflicting startup evidence")
    return dict(combined_pass=bool(passed), **{k: round(timing[k], 4) for k in fields})


def measure(path):
    # Consume existing audit products. They are measurements, never a
    # substitute for passing the combined in-guest startup and service checks.
    root = path.name.removesuffix("-logs.zip")
    if root == path.name:
        raise ValueError("Expected traceNNNx-logs.zip")
    phases = path.with_name(root+".phases")
    if not phases.exists():
        phases = path.with_name(root+"-phases.log")
    taps, = [json.loads(s.removeprefix("Feedback intervals "))
             for s in phases.read_text().splitlines() if s.startswith("Feedback intervals ")]
    drag = json.loads(path.with_name(root+".drag.json").read_text())
    replay = spacing["replay"](path, scaled=True)
    flips = spacing["replay"](path)
    with zipfile.ZipFile(path) as archive:
        timing = history(archive.read("history.log").decode().splitlines())
        tour = json.loads(archive.read("tour/tour.json"))
        audit = json.loads(archive.read("tour-audit.log"))
    if (drag["archive"] != path.name or replay["trial"] != drag["trial"]
            or not root.startswith("trace"+drag["trial"]) or tuple(taps) != APPS
            or tuple(drag["swipes"]) != spacing["KEYS"]):
        raise ValueError("Mismatched tap or drag trace")
    icons = {app: icon(tour, app, taps[app]) for app in APPS}
    # An incomplete opening window does not invalidate an earlier intact tap.
    screens = {app: audit[app.lower()]["first_ms"] if replay["launches"][app] else None
               for app in APPS}
    times = [x for launch in replay["launches"].values() if launch
             for x in launch["scaled_validate_to_present_ns"]["non_unit"]]
    first, motion, gaps = [], [], []
    for k, entry in drag["swipes"].items():
        if (audit[k]["missed_captures"] or entry["count"] < 1
                or not abs(entry["first_motion_ms"]-audit[k]["first_change_ms"]) <= .0551
                or not 0 < entry["median_ms"] < 380):
            raise ValueError("Mismatched or incomplete drag window")
        first.append(entry["first_motion_ms"])
        motion.append(entry["median_ms"])
        gaps.append(audit[k]["max_gap_without_capture_loss_ms"])
    if round(statistics.median(motion), 2) != drag["median_swipe_ms"]:
        raise ValueError("Drag summary mismatch")
    return dict(run=root, archive_sha256=hashlib.sha256(path.read_bytes()).hexdigest(), **timing,
                icon_ms=icons, layout_ms=screens, first_scroll_ms=first, tracking_ms=motion,
                swipe_max_gap_ms=gaps, long_flips=flips["long_flip"], intervals=flips["intervals"],
                late_submits=flips["late_submits"], scaled_non_unit_ns=times)


def summary(runs):
    if not runs or len({r["archive_sha256"] for r in runs}) != len(runs):
        raise ValueError("Missing or duplicate run")

    def stats(values):
        a = sorted(v for v in values if v is not None)
        if not a:
            return {"n": 0}
        return dict(n=len(a), minimum=a[0], median=round(statistics.median(a), 4),
                    maximum=a[-1], p95=a[math.ceil(.95*len(a))-1])

    result = dict(runs=len(runs), passed=sum(r["combined_pass"] for r in runs))
    for name in ("home_s", "drawer_s"):
        result[name] = stats(r[name] for r in runs)
    for name in ("icon_ms", "layout_ms"):
        result[name] = {app: stats(r[name][app] for r in runs) for app in APPS}
    for name in ("first_scroll_ms", "tracking_ms", "swipe_max_gap_ms", "scaled_non_unit_ns"):
        result[name] = stats(v for r in runs for v in r[name])
    result["swipes_over_25ms"] = sum(v > 25 for r in runs for v in r["swipe_max_gap_ms"])
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", type=Path, nargs="+")
    args = parser.parse_args()
    rows = [measure(path) for path in args.logs]
    print(json.dumps(dict(records=rows, summary=summary(rows),
                          passed_only=summary([r for r in rows if r["combined_pass"]])
                          if any(r["combined_pass"] for r in rows) else None), indent=2))
