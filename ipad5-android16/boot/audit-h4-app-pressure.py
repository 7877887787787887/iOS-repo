"""Correlate the first Files launch with verified LMKD records in a VM tour."""
import argparse
import json
from pathlib import Path
import re
import runpy
import zipfile

PRESSURE = runpy.run_path(str(Path(__file__).with_name("verify-h4-pressure-vm.py")))
PKG = "com.android.documentsui"
MONITOR = "PASS Permission Controller PID, bind, LMKD PID, monitors and later kills "
RESULT = "PASS standard KVM tour "


def correlate(logs, kills, info, report):
    """Use matching PIDs and app UIDs. Silence alone cannot prove residency."""
    span = report["app_launch"]["Files"]
    start, end = span["start_seq"], span["display_seq"]
    ids = [r[0] for r in logs]
    if ids != sorted(set(ids)) or not 0 < start < end:
        raise ValueError("Ambiguous sequence")
    if kills != [r for r in logs if r[4] == "lowmemorykiller"]:
        raise ValueError("Pressure extract does not match app log")
    # The archive omits the log priority. Cross-check against the live
    # and stopped audit that verified it before recording background_kills.
    rows = [(u, p, s, 4, m.encode()) for s, _, u, p, _, m in kills]
    events = PRESSURE["pressure_report"](rows, info)
    if events != report["background_kills"] or any(k.get("incomplete") for k in events):
        raise ValueError("Incomplete or conflicting pressure report")
    selected = [(s, t, p, tag, m) for s, t, u, p, tag, m in logs
                if u == 1000 and tag in ("ActivityTaskManager", "ActivityManager") and PKG in m]
    if len({p for _, _, p, _, _ in selected}) != 1 or selected[0][2] <= 0:
        raise ValueError("Expected one Android system server")
    proc = re.compile(r"Start proc (\d+):com\.android\.documentsui/u0a(\d+) for (.+)")
    starts = [(s, t, int(x[1]), int(x[2])+10000, x[3]) for s, t, _, tag, m in selected
              if s < end and tag == "ActivityManager" and (x := proc.fullmatch(m))]
    if (not starts or starts[0][0] >= start
            or starts[0][4] != f"broadcast {{{PKG}/{PKG}.PreBootReceiver}}"):
        raise ValueError("Pre-boot start unavailable")
    pre, _, pid, app, _ = starts[0]
    times = {}
    for s, t, _, tag, m in selected:
        if start <= s <= end and tag == "ActivityTaskManager":
            if m.startswith("START u0 {") and m.endswith(" result code=0"):
                if s == start and f"cmp={PKG}/.LauncherActivity " in m:
                    times["start"] = t
                if f"cmp={PKG}/.files.FilesActivity " in m:
                    if "redirect" in times or f" from uid {app} " not in m:
                        raise ValueError("Ambiguous redirect")
                    times["redirect"] = t
            if s == end and m.startswith(f"Displayed {PKG}/.files.FilesActivity "):
                times["display"] = t
    if (set(times) != {"start", "redirect", "display"} or
            not times["start"] < times["redirect"] < times["display"]):
        raise ValueError("Missing first launch timing")
    for key in ("redirect", "display"):
        if round((times[key]-times["start"])/1e6, 3) != span["start_to_"+key+"_ms"]:
            raise ValueError("Launch timing mismatch")
    removed = [s for s, _, _, _, _, m in kills if s < end and m.startswith(f"Kill '{PKG}' ")]
    result = dict(kills=len(kills), preboot_pid=pid, redirect_ms=span["start_to_redirect_ms"],
                  displayed_ms=span["start_to_display_ms"])
    if len(starts) == 2:
        seq, stamp, new_pid, uid, role = starts[1]
        if (len(removed) != 1 or not pre < removed[0] < start < seq < end or uid != app
                or new_pid == pid or role != f"next-top-activity {{{PKG}/{PKG}.LauncherActivity}}"
                or not times["start"] <= stamp < times["redirect"]
                or round((stamp-times["start"])/1e6, 3) != span.get("start_to_proc_ms")
                or not any(s == removed[0] and m.startswith(f"Kill '{PKG}' ({pid}), uid {app}, ")
                           for s, _, _, _, _, m in kills)):
            raise ValueError("Unverified process replacement")
        return dict(result, status="restarted", launch_pid=new_pid, kill_seq=removed[0])
    if len(starts) != 1 or removed or "start_to_proc_ms" in span:
        raise ValueError("Insufficient evidence for reuse")
    if any(s > pre and tag == "ActivityManager" and
           (m.startswith(f"Process {PKG} (pid {pid}) has died") or
            m.startswith(f"Killing {pid}:{PKG}/") or
            m.startswith(f"Start proc {pid}:{PKG}/")) for s, _, _, tag, m in selected):
        raise ValueError("Conflicting process lifetime")
    if not any(s > end and tag == "ActivityManager" and m == f"freezing {pid} {PKG}"
               for s, _, _, tag, m in selected):
        raise ValueError("Missing same-PID confirmation after display")
    return dict(result, status="reused", launch_pid=pid)


def inspect(path):
    with zipfile.ZipFile(path) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate archive member")
        history = z.read("history.log").decode().splitlines()
        monitors = [line[len(MONITOR):] for line in history if line.startswith(MONITOR)]
        passed = [line[len(RESULT):] for line in history if line.startswith(RESULT)]
        if len(passed) != 1 or len(monitors) != 1:
            raise ValueError("Incomplete combined audit")
        return correlate(json.loads(z.read("apps.json")), json.loads(z.read("pressure-evidence.json")),
                         tuple(map(int, monitors[0].split())), json.loads(passed[0]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", type=Path, nargs="+")
    args = parser.parse_args()
    failed = False
    for path in args.archives:
        try:
            print(path.name, json.dumps(inspect(path), sort_keys=True))
        except (ValueError, KeyError, TypeError, IndexError, zipfile.BadZipFile) as error:
            failed = True
            print(path.name, "Incomplete", error)
    raise SystemExit(int(failed))
