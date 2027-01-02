"""Regression tests for the default-lock-screen VM and retained startup history."""
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
history = runpy.run_path(str(HERE/"audit-h4-history.py"))
build = runpy.run_path(str(HERE/"derive-h4-motion-vm.py"))


class History(unittest.TestCase):
    def test_profile_pins(self):
        for version, profile in (("641", build["MOTION"]), ("642", build["HISTORY"])):
            self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], version)
            self.assertEqual(tuple(sorted(set(profile.changes))), profile.changes)
            with self.assertRaisesRegex(ValueError, "Unexpected VM input"):
                build["pack"](b"wrong", b"wrong", profile)
        self.assertTrue(set(build["MOTION"].changes).isdisjoint(build["HISTORY"].changes))

    @staticmethod
    def samples():
        return [(2000, 42, seq, 4, name + b": ring buffer is 8 MiB (2 MiB consumed, 76 KiB readable), "
                 b"max entry is 5120 B, max payload is 4068 B\n")
                for seq, name in enumerate((b"main", b"events", b"system"), 101)]

    def test_report(self):
        rows = self.samples()
        self.assertEqual(history["ring_writer"](rows + rows + [(2000, 42, 104, 4, b"")]), 42)

    def test_incomplete_or_conflicting_reports(self):
        rows = self.samples()
        msg = rows[2][-1]
        for invalid in (rows[:2], rows + [(2000, 10, 104, 6, b"failed")],
                        rows + [(2000, 42, 107, 4, msg)], rows[:2] + [(2000, 43, 103, 4, msg)],
                        rows[:2] + [(2000, 42, 103, 4, msg.replace(b"8 MiB", b"256 KiB"))],
                        rows[:2] + [(0, 42, 103, 4, msg)], rows[:2] + [(2000, 42, 101, 4, msg)]):
            with self.assertRaises(ValueError):
                history["ring_writer"](invalid)

    def test_matching_frequency_interval(self):
        check = history["residency"]
        base = [2500000, 2, 500, 10, 5.]
        log = ("CPU policy kHz 2500000 verified residency seconds 65.0 samples "
               f"{base} [2500000, 2, 7000, 10, 70.0]\n")
        check(base, log, 2500000, 64.9)
        for change in (log.replace("65.0", "66.0"), log.replace("500,", "100,"),
                       log.replace("7000", "6800"), log + log, "missing\n"):
            with self.assertRaises(ValueError):
                check(base, change, 2500000, 64.9)
        with self.assertRaises(ValueError):
            check(base, log, 2500000, 65.1)

    def test_deadlines_and_black_frames(self):
        boot = dict(trial="642", policy_registered=4., boot_checked=19., home=25.,
                    events=[["Swipe", [], 23.]], duration=26.)
        data = dict(events=[["Drawer", [[.5, 192, 410]], 1.]])
        def check(start=boot, focus=25.5, ms=1000., black=0):
            rows = dict(drawer=dict(first_ms=ms, black_frames=black))
            return history["timing"](start, data, rows, focus)
        self.assertEqual(check()["drawer_s"], 27.5)
        retry = dict(events=[*data["events"], ["Retry apps", [[3.4, 192, 410]], 3.5]])
        rows = dict(drawer=dict(first_ms=1000., black_frames=0), retry_home=dict(black_frames=0))
        with self.assertRaisesRegex(ValueError, "Drawer"):
            history["timing"](boot, retry, rows, 25.5)
        for case in (dict(start=dict(boot, trial="640")), dict(start=dict(boot, policy_registered=12)),
                     dict(start=dict(boot, boot_checked=25)), dict(start=dict(boot, home=30)),
                     dict(focus=30), dict(focus=22), dict(ms=3500.), dict(ms=3499.99), dict(black=1)):
            with self.assertRaises(ValueError):
                check(**case)


if __name__ == "__main__":
    unittest.main()
