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
