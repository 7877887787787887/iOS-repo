"""Validate and time the first Settings launch from the guest logs of trial 700."""
import argparse
import json
from pathlib import Path
import re
import zipfile

# Expected calls on this two-core, low-RAM profile. No suggestions or embedding.
EXPECTED = {
    "SettingsHomepageActivity": ("onCreate", "initHomepageContainer", "updateHomepageBackground",
                                 "initSearchBarView", "updateSplitLayout", "onStart"),
    "TopLevelSettings": ("onAttach", "onCreate", "onCreatePreferences", "onCreateRecyclerView",
                         "onCreateAdapter", "onStart"),
    "DashboardFragment": ("onAttach", "onCreate", "onCreatePreferences", "checkUiBlocker",
                          "refreshAllPreferences", "displayResourceTiles", "displayResourceTilesToScreen",
                          "refreshDashboardTiles", "updatePreferenceVisibility", "onViewCreated",
                          "onStart", "onResume", "updatePreferenceStates"),
}
LABELS = {f"{cls}.{method}" for cls, methods in EXPECTED.items() for method in methods}
TOP = ["SettingsHomepageActivity.onCreate", "SettingsHomepageActivity.onStart", "DashboardFragment.onResume"]


def unique(rows):
    # The memory reader can see two identical copies of one logd chunk.
    by_seq = {}
    for row in rows:
        if len(row) != 6 or any(type(v) is not int or v < 1 for v in row[:4]):
            raise ValueError("Malformed guest record")
        if by_seq.setdefault(row[0], row) != row:
            raise ValueError("Conflicting log sequence")
    return [by_seq[k] for k in sorted(by_seq)]


def analyze(apps, diagnostics, span):
    first, last = span["start_seq"], span["display_seq"]
    records = unique(r for r in apps if r[4] in ("ActivityTaskManager", "ActivityManager")
                     and "com.android.settings/" in r[5])
    endpoints = [r for r in records if r[0] in (first, last)]
    if len(endpoints) != 2:
        raise ValueError("Missing launch record")
    start, shown = endpoints
    if (start[2] != 1000 or start[2:5] != shown[2:5] or start[4] != "ActivityTaskManager"
            or not start[5].startswith("START u0 ") or "android.intent.category.LAUNCHER" not in start[5]
            or "cmp=com.android.settings/.Settings " not in start[5]
            or not shown[5].startswith("Displayed com.android.settings/.Settings for user 0:")
            or first >= last or shown[1] <= start[1]
            or round((shown[1]-start[1])/1e6, 3) != span["start_to_display_ms"]):
        raise ValueError("Launch endpoints do not match audit")
    procs = [int(m[1]) for seq, when, uid, pid, tag, msg in records
             if seq < last and uid == 1000 and pid == start[3] and tag == "ActivityManager"
             and (m := re.match(r"Start proc (\d+):com\.android\.settings/1000 ", msg))]
    if not procs:
        raise ValueError("Missing Settings process start")
    probes = unique(r for r in diagnostics if r[4] == "J72Settings")
    prev, stack, roots, calls = start[1], [], [], {}
    for seq, when, uid, pid, tag, msg in probes:
        if not (first < seq < last and prev <= when < shown[1] and uid == 1000 and pid == procs[-1]):
            raise ValueError("Unexpected process, launch or timestamp")
        prev = when
        op, _, name = msg.partition(" ")
        if name not in LABELS:
            raise ValueError("Unexpected Settings method")
        if op == "begin":
            if not stack:
                roots.append(name)
            stack.append([name, when, 0])
        elif op == "end" and stack and stack[-1][0] == name and name not in calls:
            _, before, children = stack.pop()
            total = when - before
            if stack:
                stack[-1][2] += total
            calls[name] = dict(begin_ms=round((before-start[1])/1e6, 3),
                               end_ms=round((when-start[1])/1e6, 3),
                               elapsed_ms=round(total/1e6, 3),
                               outside_nested_probes_ms=round((total-children)/1e6, 3))
        else:
            raise ValueError("Missing, duplicate or misnested marker")
    if stack or calls.keys() != LABELS or roots != TOP:
        raise ValueError("Incomplete Settings lifecycle")
    return dict(pid=procs[-1], start_to_display_ms=span["start_to_display_ms"],
                resume_end_to_display_ms=round((shown[1]-prev)/1e6, 3), calls=calls)


def collect(work):
    """Read the stopped VM's retained logd records before releasing its memory."""
    import runpy
    here = Path(__file__).resolve().parent
    memory = runpy.run_path(str(here / "test-h4-prime-navigation.py"))["guest_memory"]
    entries = runpy.run_path(str(here / "read-vm-logd.py"))["text_entries"]
    groups = {"apps.json": [], "launch-diagnostic.json": []}
    with memory(work) as mem:
        for tag in (b"ActivityTaskManager", b"ActivityManager", b"J72Settings"):
            probe = tag == b"J72Settings"
            group = groups["launch-diagnostic.json" if probe else "apps.json"]
            for uid, pid, seq, _, msg, when in entries(mem, tag, with_time=True):
                if probe or b"com.android.settings/" in msg:
                    group.append([seq, when, uid, pid, tag.decode(), msg.decode(errors="replace")])
    for name, data in groups.items():
        with (work / name).open("x") as stream:
            json.dump(sorted(data), stream)


def audit(path):
    with zipfile.ZipFile(path) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate trace file")
        boot = json.loads(z.read("tour.json"))
        if boot["trial"] != "700" or boot != json.loads(z.read("timing.log")):
            raise ValueError("Expected trial 700")
        proofs = [json.loads(line.removeprefix("PASS standard KVM tour "))
                  for line in z.read("history.log").decode().splitlines()
                  if line.startswith("PASS standard KVM tour ")]
        if len(proofs) != 1:
            raise ValueError("Missing or ambiguous navigation audit")
        return analyze(json.loads(z.read("apps.json")), json.loads(z.read("launch-diagnostic.json")),
                       proofs[0]["app_launch"]["Settings"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="Save probes in the stopped VM directory")
    parser.add_argument("traces", type=Path, nargs="*")
    ns = parser.parse_args()
    if ns.collect:
        if ns.traces:
            parser.error("Use --collect by itself")
        collect(Path.cwd())
    elif not ns.traces:
        parser.error("Supply the log archives")
    for path in ns.traces:
        print(json.dumps(dict(archive=path.name, **audit(path))))
