"""Check a series of full-resolution dual H4 runs. Count every timing miss."""
import json
import math
from pathlib import Path
import re
import runpy
from statistics import median
import sys

vm = runpy.run_path(str(Path(__file__).with_name("report-j72t-vm.py")))
must = (vm["PROFILE"], "VM H4 service timer required", "VM system log retention required",
        "VM H4 app drawer and Home required", "VM exit scan required",
        "VM only: direct init after verified cleanup", "VM exit scan finished",
        "VM host CPU 0 for observation, 1-3 for QEMU",
        "VM only: retained packaged H4 CPU, online and timer checks",
        "VM only: checked sparse 768 MiB data and fast restore verifier",
        "VM only: packaged graphics, virtual touch and launcher overlays, no Bluetooth HCI",
        "PASS packaged graphics, policy and property digests",
        "VM only: J72t ADBE userspace, simulated XR24+AR24 plane at 1536x2048")


def one(text):
    lines = text.splitlines()
    if "VM Files round trip required" in lines or "VM display pacing check required" in lines:
        raise ValueError("Use report-h4-apps.py for the Settings and Files comparison")
    for proof in must:
        if lines.count(proof) != 1:
            raise ValueError("Missing or duplicated evidence: " + proof)
    report, status = vm["evaluate"](text)
    if status not in (0, 1) or "All milestones observed by " not in report:
        raise ValueError(report)
    if lines[-1] != report:
        raise ValueError("Incomplete or inconsistent final report")
    marks = {}
    for stamp, label in re.findall(r"^([\d.]+)s observed (.+)$", text, re.M):
        marks.setdefault(label.removesuffix(" via logd"), float(stamp))
    home = marks["AR24 launcher frame"]
    boot = marks["boot completed"]
    activity = marks["Launcher3 activity displayed"]
    if not (0 < boot <= activity <= home) or int(home >= 30) != status:
        raise ValueError("Inconsistent launch timestamps")
    timing = re.findall(r"^Android activity time Launcher3 (\d+) ms$", text, re.M)
    if len(timing) != 1 or not 0 < int(timing[0]) <= activity * 1000:
        raise ValueError("Invalid launcher duration")
    values = dict(boot_s=boot, home_s=home, after_boot_s=home-boot,
                  launcher_ms=int(timing[0]), frame_delay_ms=(home-activity)*1000)
    for name in ("settings", "settings2"):
        if "VM Settings round trip required" in lines:
            matches = [line.split(" ", 3)[3] for line in lines if line.startswith("VM app " + name + " ")]
            if len(matches) != 1:
                raise ValueError("Missing settings timing")
            delay = json.loads(matches[0])["match_ms"]
            if type(delay) not in (int, float) or not 0 < delay < 10000:
                raise ValueError("Invalid settings timing")
            values[name + "_ms"] = delay
    guest, = [l for l in lines if l.startswith("Private guest: ")]
    profile = ("VM fallback confirmation required" in lines,
               "VM KVM worker cores verified 2 and 3" in lines)
    return guest, profile, values


def summarize(paths):
    guests, rows, profiles = set(), [], set()
    for path in paths:
        guest, profile, values = one(path.read_text())
        if guest in guests:
            raise ValueError("Repeated guest")
        guests.add(guest)
        profiles.add(profile)
        rows.append(values)
    if len(rows) < 2 or len(profiles) != 1:
        raise ValueError("Use at least two runs from one overlay and worker configuration")
    misses = sum(r["home_s"] >= 30 for r in rows)
    overlay, pinned = profiles.pop()
    print(f"Runs {len(rows)}, fallback overlay {overlay}, workers pinned {pinned}, strict misses {misses}")
    for key in sorted(set().union(*rows)):
        data = sorted(row[key] for row in rows if key in row)
        p95 = data[math.ceil(.95 * len(data)) - 1]
        print(f"{key} n={len(data)} min={data[0]:.3f} median={median(data):.3f} "
              f"p95={p95:.3f} max={data[-1]:.3f}")
    return int(misses > 0)


if __name__ == "__main__":
    sys.exit(summarize([Path(p) for p in sys.argv[1:]]))
