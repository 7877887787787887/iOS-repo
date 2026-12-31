import contextlib
import io
from pathlib import Path
import runpy
import unittest

probe = runpy.run_path(str(Path(__file__).with_name("ipc-preview.py")))
cadence = probe["cadence"]


def series(skips=0):
    steps = [i + (skips if i >= 80 else 0) for i in range(181)]
    return [(50 + i, 1000000 + round(i * 1000000 / 60)) for i in steps]


class DisplayTiming(unittest.TestCase):
    def summary(self, ticks):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            cadence(ticks)
        return output.getvalue()

    def test_held_update(self):
        check = probe["check_release"]
        with contextlib.redirect_stdout(io.StringIO()):
            check([100, 180000100], 90, 180000120, 2)
        for start, release, stamp, step in ((90, 180000100, 180000120, 2),
                                             (100, 180000099, 180000120, 2),
                                             (100, 180000100, 180000099, 2),
                                             (100, 180000100, 180000120, 4)):
            with self.assertRaises(ValueError):
                check([start, release], 90, stamp, step)

    def test_atomic_contract(self):
        rows = ["PASS VKMS atomic missing FB and bad fence rejected valid tested unchanged",
                "PASS VKMS atomic 181 output fences 180 input fences"]
        verify = probe["atomic_evidence"]
        verify([rows[0], "unrelated", rows[1]])
        for invalid in ([], rows[:1], rows[1:], rows[::-1], rows + rows,
                        [rows[0], rows[1].replace("180", "179")]):
            with self.assertRaises(ValueError):
                verify(invalid)

    def test_regular(self):
        self.assertIn("60.000 fps, 0 skipped refreshes, p95 16667 us", self.summary(series()))

    def test_late(self):
        result = self.summary(series(2))
        self.assertIn("59.341 fps, 2 skipped refreshes", result)
        self.assertIn("max 50000 us", result)

    def test_incomplete(self):
        for rows in (series()[:-1], series() + [(500, 9999999)]):
            with self.assertRaises(ValueError):
                cadence(rows)

    def test_duplicate_or_backward(self):
        for pos in (0, 1):
            for delta in (0, -1):
                rows = [list(row) for row in series()]
                rows[2][pos] = rows[1][pos] + delta
                with self.assertRaises(ValueError):
                    cadence(rows)

    def test_inconsistent(self):
        rows = [(seq, t // 2) for seq, t in series()]
        with self.assertRaises(ValueError):
            cadence(rows)


if __name__ == "__main__":
    unittest.main()
