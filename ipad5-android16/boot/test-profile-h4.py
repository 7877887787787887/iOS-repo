import runpy
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

probe = runpy.run_path(str(Path(__file__).with_name("profile-h4-launch.py")))
events = probe["events"]


def frame(tag=30009, seq=1, name=probe["LAUNCHER"][0], duration=5000):
    payload = (struct.pack("<IBBBiBiBI", tag, 3, 4, 0, 0, 0, 42, 2, len(name)) + name
               + struct.pack("<Bi", 0, duration))
    return probe["HEADER"].pack(1000, 123, 234, seq, 30, 500, len(payload)) + payload


class Test(unittest.TestCase):
    @staticmethod
    def sample(seq, ms, i, values, uid=2000, pid=321, start=1900, uptime=None, newline=True):
        uptime = f"{(22000+ms)/1000:.2f}" if uptime is None else uptime
        data = b"\x04J72LaunchCPU\0" + f"{i} {pid} {uptime} {start} {values}".encode()
        data += b"\n\0" if newline else b"\0"
        return probe["HEADER"].pack(uid, 351, 351, seq, 100, ms*10**6, len(data)) + data

    def test_scheduler_intervals(self):
        a = self.sample(10, 10, 1, "R 4 2 -2 0 60000000 200000000")
        b = self.sample(11, 240, 2, "S 13 4 -4 1 170000000 290000000")
        marks = [(100100000000, 321, "user")]
        report = probe["scheduler_report"]
        self.assertEqual(report(b + a + b, marks), [
            "VM Launcher CPU -90.0 to 140.0 ms ran 110.0 ms queued 90.0 ms state S nice -4 cpu 1"])
        for invalid in ([], marks * 2, marks + [(100500000000, 432, "activity")]):
            self.assertEqual(report(a+b, invalid), [])
        for bad in (self.sample(10, 240, 2, "R 13 4 0 1 170000000 290000000"),
                    self.sample(11, 240, 2, "S 13 4 -4 1 170000000 290000000", start=2000),
                    self.sample(11, 240, 2, "S 13 4 -4 1 170000000 120000000"),
                    self.sample(11, 240, 2, "S 13 4 -4 1 170000000 290000000", uptime="25.00")):
            self.assertFalse(report(a + bad, marks))

    def test_scheduler_without_schedstat(self):
        a = self.sample(1, 10, 0, "R 9 2 0 0 - -")
        b = self.sample(2, 240, 1, "R 14 3 0 1 - -", newline=False)
        report = probe["scheduler_report"]
        marks = [(100100000000, 321, "user")]
        self.assertIn("ran 6 ticks queued unavailable", report(a+b, marks)[0])
        for bad in (b[:-1], b[1:], b.replace(b"\x04J72", b"\x05J72"),
                    self.sample(2, 240, 1, "R 14 3 0 1 - -", uid=1000),
                    self.sample(2, 240, 1, "R 14 3 0 1 - -", pid=555),
                    self.sample(2, 240, 1, "R 14 3 0 1 80000000 0"),
                    self.sample(2, 240, 1, "R 14 3 0 1 - - junk"),
                    self.sample(2, 240, 2, "R 14 3 0 1 - -")):
            self.assertEqual(report(a+bad, marks), [])

    def test_taskbar_timing(self):
        def record(tag, msg, seq, ms, tid=321, level=3):
            data = bytes([level]) + tag + b"\0" + msg + b"\0"
            return probe["HEADER"].pack(10100, 321, tid, seq, 100, ms*10**6, len(data)) + data
        unlock = record(b"TouchInteractionService", b"onUserUnlocked: userId=0", 10, 22)
        build = record(b"TaskbarManager", b"recreateTaskbarForDisplay: creating taskbar", 11, 97)
        attach = record(b"TaskbarManager", b"setActivity: mActivity=private", 12, 123)
        junk = record(b"TaskbarManager", b"other", 13, 154)
        junk += record(b"TaskbarManager", b"onUserUnlocked displayId=0", 14, 120, tid=322)
        junk += record(b"TaskbarManager", b"onUserUnlocked displayId=0", 15, 127, level=6)
        self.assertEqual(probe["taskbar_report"](unlock+attach+build+build+junk), [
            "VM Quickstep 0.0 ms user", "VM Quickstep 75.0 ms build", "VM Quickstep 101.0 ms activity",
            "VM taskbar intervals incomplete"])
        self.assertEqual(probe["taskbar_report"](build+attach), [])
        self.assertEqual(probe["taskbar_report"](unlock+record(
            b"TaskbarManager", b"onUserUnlocked displayId=0", 10, 30)), [])
        self.assertEqual(probe["taskbar_report"](unlock+record(
            b"TaskbarManager", b"onUserUnlocked displayId=0", 11, 20)), [])

    def test_taskbar_phases(self):
        phases = probe["taskbar_phases"]
        marks = [(int(ms * 10**6), 321, label) for ms, label in zip(
            (0, 91.3, 91.4, 91.5, 1274.6, 1274.8, 2742.7, 2833.5, 2833.6, 4885.1),
            probe["STEPS"], strict=True)]
        expected = [("to-profile", 91.5), ("profile", 1183.1), ("clear", 0.2),
                    ("construct", 1467.9), ("attach", 90.9), ("to-activity", 2051.5)]
        self.assertEqual(phases([(0, 321, "profile")] + marks), expected)
        self.assertEqual(phases(marks[:4] + [(10**9, 321, "grid-ready")] + marks[4:]), expected)
        for bad in (marks[:-1], marks + marks, marks[:2] + marks[3:],
                    marks[:3] + marks[2:], marks[:-1] + [(1, 321, "activity")],
                    marks[:-1] + [(5*10**9, 123, "activity")]):
            self.assertIsNone(phases(bad))

    def test_real_layout_and_duplicate(self):
        self.assertEqual(events(frame() * 2), [(30000000500, "display", 5000)])

    def test_bad_records(self):
        for item in (frame(30008), frame(seq=0), frame(duration=-1), frame(name=probe["APP"]),
                     frame(name=probe["LAUNCHER"][0] + b"2"), frame()[1:], frame()[:-1]):
            self.assertFalse(events(item))
        self.assertFalse(events(struct.pack("<I", 11001) + frame()[4:]))

    def test_rolling_chunks(self):
        callback = (123456, "create", 32)
        display = (123457, "display", 100)
        collect = probe["collect"]
        with patch.dict(collect.__globals__, events=unittest.mock.Mock(
                side_effect=[[callback], [callback], [display]])), patch("time.sleep"):
            self.assertEqual(collect(None, 16), [callback, display])

    def test_phase_guards(self):
        phases = probe["phases"]
        rows = [(0, "request", None), (2000000000, "create", 125),
                (3000000000, "display", 3001)]
        self.assertEqual(phases(rows), (1875, 125, 1000))
        for invalid in (rows[1:], rows + rows[:1], rows[:2] + [(2500000000, "display", 3600)],
                        rows[:1] + [(1000000, "create", 125)] + rows[-1:]):
            self.assertIsNone(phases(invalid))

    def test_callback(self):
        component = probe["LAUNCHER"][1]
        data = (struct.pack("<IBBBiBI", 30057, 3, 4, 0, 123, 2, len(component))
                + component + struct.pack("<BI", 2, 4) + b"test" + struct.pack("<Bq", 1, 122))
        self.assertEqual(events(probe["HEADER"].pack(10123, 22, 22, 4, 19, 5, len(data)) + data),
                         [(19000000005, "create", 122)])


if __name__ == "__main__":
    unittest.main()
