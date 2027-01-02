"""Test the optional NumPy-based VM gesture audit on the ARM64 capture host."""
from pathlib import Path
import runpy
import unittest
import numpy as np

check = runpy.run_path(str(Path(__file__).with_name("audit-h4-drag.py")))


class Drag(unittest.TestCase):
    def setUp(self):
        self.img = np.random.default_rng(687).integers(0, 256, (512, 384, 3), np.uint8)
        # Simulate text and blank space. Full-field noise has no distinctive
        # horizontal structure after pooling and should be rejected.
        self.img[np.random.default_rng(688).random(512) < .45, :, :] = 255
        self.base = self.img.tobytes()

    def test_both_directions_have_a_known_tracking_delay(self):
        for direction in (-1, 1):
            points = [(n/100, 182, 256+direction*n*5) for n in range(41)]
            samples = [(n/100, np.roll(self.img, direction*(n-5)*5, axis=0).tobytes())
                       for n in range(6, 39, 2)]
            report = check["drag"](points, samples, self.base)
            self.assertEqual(report["first_motion_ms"], 60)
            self.assertEqual(report["median_ms"], 50)
            self.assertEqual(report["p95_ms"], 50)
            self.assertEqual(report["count"], 15)
            self.assertEqual(report["min_correlation"], 1)

    def test_ambiguous_repeated_rows_and_no_signal(self):
        for rgb in (bytes(len(self.base)), np.tile(self.img[:8], (64, 1, 1)).tobytes()):
            ref = check["features"](rgb)
            with self.assertRaisesRegex(ValueError, "Uncertain"):
                check["locate"](ref, ref, 1)
        with self.assertRaisesRegex(ValueError, "length"):
            check["features"](self.base[:-1])

    def test_invalid_input_or_reversal(self):
        path = [(0., 0, 0), (.2, 0, 100), (.4, 0, 200)]
        with self.assertRaisesRegex(ValueError, "monotonically"):
            check["drag"]([path[0], path[2], path[1]], [], self.base)
        frames = [(.1, np.roll(self.img, 22, axis=0).tobytes()),
                  (.12, np.roll(self.img, 19, axis=0).tobytes())]
        with self.assertRaisesRegex(ValueError, "backwards"):
            check["drag"](path, frames, self.base)
        with self.assertRaisesRegex(ValueError, "Insufficient"):
            check["drag"](path, frames[:1], self.base)

    def test_original_export_timing_and_overlapping_updates(self):
        from math import inf, nextafter
        slots = runpy.run_path(str(Path(__file__).with_name("audit-h4-travel.py")))["original_slots"]
        times = [.0001, .020, 2/60, nextafter(2/60, inf), .084]
        self.assertEqual(slots([(t, i*2) for i, t in enumerate(times)]), [0, 2, 2, 3, 6])
        for frames in ([], [(.020, 2)], [(0, 2), (.02, 2)], [(0, 2), (0, 4)]):
            with self.assertRaises(ValueError):
                slots(frames)

    def test_unrelated_capture(self):
        with self.assertRaisesRegex(ValueError, "does not match"):
            check["measure"]({}, {}, lambda _: b'{"events":[]}')


if __name__ == "__main__":
    unittest.main()
