"""Check guest startup evidence and the isolated Settings builds."""
import copy
from pathlib import Path
import runpy
import unittest

here = Path(__file__).resolve().parent
audit = runpy.run_path(str(here / "audit-h4-settings.py"))
derive = runpy.run_path(str(here / "derive-h4-motion-vm.py"))
guests = runpy.run_path(str(here / "record-h4-keyguard.py"))["GUESTS"]


def fixture():
    apps = [
        [2, 50, 1000, 12, "ActivityManager", "Start proc 234:com.android.settings/1000 for broadcast"],
        [5, 1000000, 1000, 12, "ActivityTaskManager",
         "START u0 {cat=[android.intent.category.LAUNCHER] cmp=com.android.settings/.Settings bnds=[]}"],
        [100, 101000000, 1000, 12, "ActivityTaskManager", "Displayed com.android.settings/.Settings for user 0: +100ms"],
    ]
    rows = []

    def event(label):
        rows.append([10+len(rows), 2000000+len(rows)*1000000, 1000, 234, "J72Settings", label])

    for i, name in enumerate(audit["TOP"]):
        event("begin "+name)
        if i == 1:
            for other in sorted(audit["LABELS"].difference(audit["TOP"])):
                event("begin "+other)
                event("end "+other)
        event("end "+name)
    return apps, rows, dict(start_seq=5, display_seq=100, start_to_display_ms=100)


class TestSettings(unittest.TestCase):
    def test_spans(self):
        apps, rows, span = fixture()
        report = audit["analyze"](apps + [apps[1]], rows[::-1] + [rows[1]], span)
        self.assertEqual(report["resume_end_to_display_ms"], 50)
        self.assertEqual(report["calls"][audit["TOP"][1]]["outside_nested_probes_ms"], 23)

    def test_gaps(self):
        apps, rows, span = fixture()
        for i in range(len(rows)):
            with self.assertRaises(ValueError):
                audit["analyze"](apps, rows[:i]+rows[i+1:], span)
        with self.assertRaises(ValueError):
            audit["analyze"](apps, rows[:3]+rows[5:], span)

    def test_conflict(self):
        apps, rows, span = fixture()
        for field, val in [(0, 101), (1, 1), (2, 1001), (3, 233), (4, "ActivityManager"), (5, "end fake")]:
            broken = copy.deepcopy(rows)
            broken[4][field] = val
            with self.assertRaises(ValueError):
                audit["analyze"](apps, broken, span)
        with self.assertRaises(ValueError):
            audit["analyze"](apps, rows + [rows[0][:5]+["end fake"]], span)

    def test_launch(self):
        apps, rows, span = fixture()
        for n in range(3):
            with self.assertRaises(ValueError):
                audit["analyze"](apps[:n]+apps[n+1:], rows, span)
        with self.assertRaises(ValueError):
            audit["analyze"](apps, rows, dict(span, start_to_display_ms=99))

    def test_outer_views(self):
        apps, rows, span = fixture()
        stack = ["+setAdapter", "-setAdapter", "+onMeasure", "+dispatchLayoutStep2",
                 "-dispatchLayoutStep2", "-onMeasure", "+onLayout", "-onLayout", "+draw", "-draw"]
        for i, item in enumerate(stack):
            tick = (8+i if i < 2 else 58+i)
            msg = ("begin " if item.startswith("+") else "end ") + "RecyclerView." + item[1:]
            when = (1210000 + i*210000) if i < 2 else tick*1000000
            rows.append([tick, when, 1000, 234, "J72Views", msg])
        spans = audit["analyze"](apps, rows, span, views=True)["views"]
        self.assertEqual(spans["layout_passes_ms"], [1])
        self.assertEqual(spans["draw_end_to_display_ms"], 34)
        bad = [59, 59000000, 1000, 234, "J72Views", "end LinearLayoutManager.fill"]
        with self.assertRaises(ValueError):
            audit["analyze"](apps, rows+[bad], span, views=True)
        self.assertEqual(audit["analyze"](apps, audit["outer_views"](rows+[bad]), span, views=True)["views"], spans)
        for i in range(10):
            missing = rows.copy()
            missing.pop(-1-i)
            with self.assertRaises(ValueError):
                audit["analyze"](apps, audit["outer_views"](missing), span, views=True)

    def test_layout_decision(self):
        apps, _, span = fixture()
        self.assertEqual(audit["launch_span"](apps), span)
        record = [60, 86000000, 1000, 234, "J72HomeList", "decision 0"]
        self.assertTrue(audit["layout_decision"](apps, [record], span)["reused"])
        fallback = record[:5]+["decision 6"]
        self.assertFalse(audit["layout_decision"](apps, [fallback], span)["reused"])
        for field, value in ((0, 4), (1, 101000001), (2, 1001), (3, 235), (4, "Other"), (5, "decision 99")):
            invalid = record.copy()
            invalid[field] = value
            with self.assertRaises(ValueError):
                audit["layout_decision"](apps, [invalid], span)
        with self.assertRaises(ValueError):
            audit["layout_decision"](apps, [record, fallback], span)
        with self.assertRaises(ValueError):
            audit["launch_span"](apps + [[10] + apps[1][1:]])

    def test_pointer_evidence(self):
        apps, _, span = fixture()
        decision = [60, 86000000, 1000, 234, "J72HomeList", "decision 0"]
        pointer = [59, 85000000, 1000, 234, "J72Pointer", "unbuffered"]
        check = audit["layout_decision"]
        self.assertTrue(check(apps, [pointer, decision], span, pointer=True)["pointer_requested"])
        for field, wrong in ((0, 61), (1, 89000000), (2, 1200), (3, 236), (5, "idle")):
            bad = pointer.copy()
            bad[field] = wrong
            with self.assertRaises(ValueError):
                check(apps, [bad, decision], span, pointer=True)
        with self.assertRaises(ValueError):
            check(apps, [pointer, decision], span)
        with self.assertRaises(ValueError):
            check(apps, [decision], span, pointer=True)

    def test_body_pixels(self):
        api = runpy.run_path(str(here / "compare-h4-settings.py"))
        frame = bytearray(384*512*3)
        a = api["body"](bytes(frame))
        frame[12*384*3-1] = 123
        frame[453*384*3] = 55
        self.assertEqual(a, api["body"](bytes(frame)))
        frame[12*384*3] = 80
        frame[12*384*3+1] = 72
        frame[453*384*3-1] = 242
        sample = api["body"](bytes(frame))
        result = api["compare"]([a]*7, [a]*6+[sample])
        self.assertEqual(result[-1], dict(changed_pixels=2, peak_channel_delta=242, bounds=[0, 12, 383, 452]))
        self.assertEqual(sum(row["changed_pixels"] for row in result), 2)
        with self.assertRaises(ValueError):
            api["compare"]([a]*6, [a]*7)

    def test_bindings(self):
        old = derive["SCROLL_TILES"]
        for name, trial, count in (("SETTINGS_TIMING", "700", 29464), ("SETTINGS_IMAGE", "701", 11521),
                                   ("SETTINGS_VIEWS", "702", 31724),
                                   ("SETTINGS_LAYOUT", "703", 31736),
                                   ("SETTINGS_POINTER", "704", 31732)):
            item = derive[name]
            self.assertEqual(item.parent.guest, old.ramdisk)
            self.assertEqual(item.parent.system, old.target_system)
            self.assertEqual(item.vendor, old.vendor)
            self.assertEqual(guests[item.ramdisk], trial)
            self.assertEqual(item.changes, tuple(sorted(set(item.changes))))
            self.assertEqual(len(item.changes), count)
            self.assertNotIn(item, derive["DRIVERS"])
            with self.assertRaises(ValueError):
                derive["files_clusters"](None, bytes(1), item)


if __name__ == "__main__":
    unittest.main()
