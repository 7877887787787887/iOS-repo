"""Check guest lifecycle evidence and the two isolated Settings builds."""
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

    def test_bindings(self):
        old = derive["SCROLL_TILES"]
        for name, trial, count in (("SETTINGS_TIMING", "700", 29464), ("SETTINGS_IMAGE", "701", 11521)):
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
