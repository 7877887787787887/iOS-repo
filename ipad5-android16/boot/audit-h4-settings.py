"""Validate and time the first Settings launch from the guest logs of trials 700, 702, 703, 704, 705, 707, 714 and 715."""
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


VIEWS = {
    "RecyclerView": ("setAdapter", "onMeasure", "onLayout", "draw", "dispatchLayout",
                     "dispatchLayoutStep1", "dispatchLayoutStep2", "dispatchLayoutStep3"),
    "RecyclerView$Adapter": ("bindViewHolder", "createViewHolder"),
    "LinearLayoutManager": ("onLayoutChildren", "fill", "layoutChunk"),
}
VIEW_NAMES = {c+"."+m for c, names in VIEWS.items() for m in names}


def first_draw(diagnostics, span, pid, start_ns, display_ns, resume_end_ns):
    """Use only the same process and guest log clock. All durations include marker overhead."""
    rows = unique(r for r in diagnostics if r[4] == "J72Views")
    stack, spans = [], []
    previous = start_ns
    for seq, when, uid, writer, _, message in rows:
        if (uid != 1000 or writer != pid or not span["start_seq"] < seq < span["display_seq"]
                or not previous <= when < display_ns):
            raise ValueError("Unexpected view probe identity, launch or timestamp")
        previous = when
        action, _, label = message.partition(" ")
        if label not in VIEW_NAMES:
            raise ValueError("Unknown view probe")
        if action == "begin":
            stack.append([label, when, 0])
        elif action == "end" and stack and stack[-1][0] == label:
            _, begin, children = stack.pop()
            if stack:
                stack[-1][2] += when-begin
            spans.append((label, begin, when, when-begin-children, len(stack)))
        else:
            raise ValueError("Mismatched view markers")
    if stack or not spans or spans[-1][0] != "RecyclerView.draw":
        raise ValueError("Missing first draw")
    groups = {}
    for label, a, b, own, depth in spans:
        groups.setdefault(label, []).append((a, b, own, depth))
    if (len(groups.get("RecyclerView.draw", [])) != 1
            or len(groups.get("RecyclerView.setAdapter", [])) != 1
            or len(groups.get("RecyclerView.onLayout", [])) != 1
            or not groups.get("RecyclerView.onMeasure") or not groups.get("RecyclerView.dispatchLayoutStep2")
            or not groups["RecyclerView.setAdapter"][0][1] < resume_end_ns
            <= groups["RecyclerView.onMeasure"][0][0] < groups["RecyclerView.onLayout"][0][0]
            < groups["RecyclerView.draw"][0][0]):
        raise ValueError("Unexpected first layout order")
    by_name = {}
    for key, items in groups.items():
        by_name[key] = dict(count=len(items), elapsed_ms=round(sum(b-a for a,b,_,_ in items)/1e6, 3),
                            outside_nested_probes_ms=round(sum(v[2] for v in items)/1e6, 3),
                            first_ms=round((items[0][1]-items[0][0])/1e6, 3))
    return dict(groups=by_name,
                layout_passes_ms=[round((b-a)/1e6, 3)
                                  for a,b,_,_ in groups["RecyclerView.dispatchLayoutStep2"]],
                resume_end_to_measure_ms=round((groups["RecyclerView.onMeasure"][0][0]-resume_end_ns)/1e6, 3),
                roots=[[name, round((a-start_ns)/1e6, 3), round((b-start_ns)/1e6, 3)]
                       for name, a, b, _, depth in spans if not depth],
                draw_end_to_display_ms=round((display_ns-spans[-1][2])/1e6, 3))


def analyze(apps, diagnostics, span, *, views=False):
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
    result = dict(pid=procs[-1], start_to_display_ms=span["start_to_display_ms"],
                  resume_end_to_display_ms=round((shown[1]-prev)/1e6, 3), calls=calls)
    if views:
        result["views"] = first_draw(diagnostics, span, procs[-1], start[1], shown[1], prev)
    return result


def collect(work):
    """Read the stopped VM's retained logd records before releasing its memory."""
    import runpy
    here = Path(__file__).resolve().parent
    memory = runpy.run_path(str(here / "test-h4-prime-navigation.py"))["guest_memory"]
    entries = runpy.run_path(str(here / "read-vm-logd.py"))["text_entries"]
    groups = {"apps.json": [], "launch-diagnostic.json": []}
    with memory(work) as mem:
        for tag in (b"ActivityTaskManager", b"ActivityManager", b"J72Settings", b"J72Views", b"J72HomeList", b"J72Pointer"):
            probe = tag in (b"J72Settings", b"J72Views", b"J72HomeList", b"J72Pointer")
            group = groups["launch-diagnostic.json" if probe else "apps.json"]
            for uid, pid, seq, _, msg, when in entries(mem, tag, with_time=True):
                if probe or b"com.android.settings/" in msg:
                    group.append([seq, when, uid, pid, tag.decode(), msg.decode(errors="replace")])
    for name, data in groups.items():
        with (work / name).open("x") as stream:
            json.dump(sorted(data), stream)


def launch_span(apps):
    """Independently find the sole Settings launch, excluding FallbackHome."""
    records = unique(r for r in apps if r[4] == "ActivityTaskManager" and "com.android.settings/" in r[5])
    starts = [x for x in records if x[5].startswith("START u0 ") and "cmp=com.android.settings/.Settings " in x[5]]
    ends = [x for x in records if x[5].startswith("Displayed com.android.settings/.Settings for user 0:")]
    if len(starts) != 1 or len(ends) != 1 or starts[0][0] >= ends[0][0] or starts[0][1] >= ends[0][1]:
        raise ValueError("Missing or ambiguous Settings launch")
    return dict(start_seq=starts[0][0], display_seq=ends[0][0],
                start_to_display_ms=round((ends[0][1]-starts[0][1])/1e6, 3))


def outer_views(diagnostics):
    # The row probes may be split across log pages. Never infer missing calls.
    # These five independent outer methods must still pair and nest exactly.
    keys = {"RecyclerView."+key for key in ("onMeasure", "setAdapter", "onLayout",
                                           "dispatchLayoutStep2", "draw")}
    return [r for r in diagnostics if r[4] != "J72Views" or r[5].partition(" ")[2] in keys]


def layout_decision(apps, diagnostics, span, *, pointer=False):
    records = unique(r for r in apps if r[4] in ("ActivityTaskManager", "ActivityManager")
                     and "com.android.settings/" in r[5])
    a, b = [r for r in records if r[0] in (span["start_seq"], span["display_seq"])]
    rows = unique(r for r in diagnostics if r[4] == "J72HomeList")
    if len(rows) != 1 or a[2] != 1000 or a[2:5] != b[2:5] or "android.intent.category.LAUNCHER" not in a[5]:
        raise ValueError("Missing Settings decision or conflicting server")
    seq, when, uid, pid, _, text = rows[0]
    starts = [int(m[1]) for n, ts, user, server, tag, msg in records
              if n < b[0] and server == a[3] and user == 1000 and tag == "ActivityManager"
              and (m := re.match(r"Start proc (\d+):com\.android\.settings/1000 ", msg))]
    decision = re.fullmatch("decision ([0-8])", text)
    if (not starts or pid != starts[-1] or uid != 1000 or not decision
            or not a[0] < seq < b[0] or not a[1] < when < b[1]):
        raise ValueError("Decision outside Settings process or launch")
    probes = unique(r for r in diagnostics if r[4] == "J72Pointer")
    if pointer:
        if (decision[1] != "0" or len(probes) != 1 or probes[0][2:4] != rows[0][2:4]
                or probes[0][5] != "unbuffered" or not a[0] < probes[0][0] < seq
                or not a[1] < probes[0][1] <= when):
            raise ValueError("No matching immediate pointer dispatch request in Settings")
    elif probes:
        raise ValueError("Unexpected pointer request on a layout-only run")
    return dict(pointer_requested=pointer, decision=int(decision[1]), reused=decision[1] == "0",
                start_to_decision_ms=round((when-a[1])/1e6, 3), start_to_display_ms=span["start_to_display_ms"])


def audit(path, *, outer_only=False):
    with zipfile.ZipFile(path) as z:
        if len(z.namelist()) != len(set(z.namelist())):
            raise ValueError("Duplicate trace file")
        boot = json.loads(z.read("tour.json"))
        if boot["trial"] not in ("700", "702", "703", "704", "705", "707", "714", "715") or boot != json.loads(z.read("timing.log")):
            raise ValueError("Expected trial 700, 702, 703, 704, 705, 707, 714 or 715")
        proofs = [json.loads(line.removeprefix("PASS standard KVM tour "))
                  for line in z.read("history.log").decode().splitlines()
                  if line.startswith("PASS standard KVM tour ")]
        apps = json.loads(z.read("apps.json"))
        dx = json.loads(z.read("launch-diagnostic.json"))
        span = launch_span(apps)
        if len(proofs) > 1 or (proofs and any(proofs[0]["app_launch"]["Settings"][k] != v
                                              for k, v in span.items())):
            raise ValueError("Conflicting navigation audit")
        if outer_only:
            if boot["trial"] != "702":
                raise ValueError("Expected list probe build")
            out = analyze(apps, outer_views(dx), span, views=True)
            out.update(scope="outer intervals only", navigation_passed=bool(proofs))
            return out
        if not proofs:
            raise ValueError("Missing navigation audit")
        if boot["trial"] in ("703", "704", "705", "707", "714", "715"):
            return layout_decision(apps, dx, span, pointer=boot["trial"] in ("704", "705", "707", "714", "715"))
        return analyze(apps, dx, span, views=boot["trial"] == "702")



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collect", action="store_true", help="Save probes in the stopped VM directory")
    parser.add_argument("--outer-only", action="store_true", help="Only assess paired outer intervals on 702")
    parser.add_argument("traces", type=Path, nargs="*")
    ns = parser.parse_args()
    if ns.collect:
        if ns.traces or ns.outer_only:
            parser.error("Use --collect by itself")
        collect(Path.cwd())
    elif not ns.traces:
        parser.error("Supply the log archives")
    for path in ns.traces:
        print(json.dumps(dict(archive=path.name, **audit(path, outer_only=ns.outer_only))))
