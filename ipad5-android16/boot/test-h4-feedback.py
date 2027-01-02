"""Feedback tests for the J72t tablet launcher and raw preview comparison."""
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
feedback = runpy.run_path(str(HERE / 'h4-feedback.py'))
compare = runpy.run_path(str(HERE / 'compare-h4-taps.py'))


class Feedback(unittest.TestCase):
    def test_direct_header_preserves_checked_click(self):
        source = (HERE / "tablet-style/TabletHeader.java").read_text()
        changed = feedback["header"](source)
        self.assertEqual(changed.count("view.setOnTouchListener("), 1)
        self.assertIn("MotionEvent.ACTION_DOWN && v.isEnabled() && v.isClickable()", changed)
        self.assertLess(changed.index("v.setPressed(true)"), changed.index("view.setOnClickListener"))
        self.assertIn("return false;", changed.split("view.setOnTouchListener")[1].split("view.setOnClickListener")[0])
        self.assertEqual(changed.count("startActivity("), 1)
        self.assertIn("if (launch != null)", changed)
        self.assertIn("v.setEnabled(false)", changed)
        with self.assertRaises(ValueError):
            feedback["header"](source.replace("deskclock", "other"))

    def test_wrong_launcher_rejected_before_compilation(self):
        with self.assertRaises(ValueError):
            feedback["feedback_dex"](None, None, b"wrong")
        for suffix, (prior, updated) in feedback["PINS"].items():
            self.assertEqual(prior, feedback["motion"]["DOCK_PINS"][suffix][1])
            self.assertNotEqual(prior, updated)

    def test_feedback_region_threshold(self):
        change = compare["changed"]
        before = bytes(384*512*3)
        after = bytearray(before)
        after[1] = 255
        self.assertFalse(change(before, after, 168, 168))
        pos = 3 * (384*168 + 168) + 1
        for i in range(4):
            after[pos+6*i] = 100
        self.assertFalse(change(before, after, 168, 168))
        after[pos+24] = 7
        self.assertTrue(change(before, after, 168, 168))
        self.assertFalse(change(before, after, 57, 44))
        with self.assertRaises(ValueError):
            change(before, after[:-1], 168, 168)
        with self.assertRaises(ValueError):
            change(before, after, 8, 10)

    def test_first_feedback_requires_the_same_submission_and_home_pixels(self):
        def plane(z, height, y=0):
            return [z, 262146, 2160 if not z else 1536, height, 875708993,
                    8704 if not z else 6144, 2, 59 if not z else 25, 0, y, 1536, min(2048,y+height)]
        layers = [plane(0,2400), plane(1,2048), plane(2,48), plane(3,268,1780)]
        event = dict(t=1., release=1.04, response=.05, seq=8, missed=0)
        commit = [8,0x31544b56,15000000,15100000,15200000,15900000,18000000]
        row = [8,11,5000000,13900000,0,14000000,15300000,18000000,"home",layers]
        call = compare["feedback_phase"]
        result = call(event,15200000,[commit],[row],1.001)
        self.assertEqual(result,dict(seq=8, contact_to_preview_ms=50, validate_to_present_ms=9,
                                     validate_to_copy_end_ms=10.9, submit_to_flip_ms=3, qmp_round_trip_ms=1))
        for bad in (dict(event,missed=1),dict(event,seq=10)):
            with self.assertRaises(ValueError):
                call(bad,15200000,[commit],[row])
        for stamps, commits, records, ack in (
                (1,[commit],[row],None), (15200000,[commit,commit],[row],None),
                (15200000,[commit],[row,row],None), (15200000,[commit],[row],1.06),
                (15200000,[commit],[row[:-1]+[layers[:-1]]],None),
                (15200000,[commit],[row[:4]+[14000000]+row[5:]],None)):
            with self.assertRaises(ValueError):
                call(event,stamps,commits,records,ack)

    def test_launch_gaps_include_waits_and_record_missed_samples(self):
        class Tour:
            times = [0.2, 1.05, 1.1, 1.7, 2.]
            seq = [12, 14, 16, 20, 22]
        event = dict(t=1., response=.05)
        result = compare["screen_timing"](Tour(), event, 4)
        self.assertAlmostEqual(result["preview_gap"], .6)
        self.assertEqual(result["screen_missed"], 1)
        self.assertEqual(result["screen"], 1.)
        with self.assertRaises(ValueError):
            compare["screen_timing"](Tour(), dict(t=1., response=.3), 2)

    def test_app_timer_rejects_blank_screen_even_after_feedback(self):
        class Blank:
            metrics = {"Settings": {"t": 1., "response": .05}}
            times = [.75, 1., 1.05, 1.9, 3.8]
            def frame(self, i):
                return bytes(384*512*3)
        with self.assertRaisesRegex(ValueError, "No matching app layout"):
            compare["app_screens"](Blank())

    def test_response_windows_retain_stall_and_reject_capture_loss(self):
        class Sample:
            times = [.4, 1.04, 1.06, 1.74, 2., 3.6]
            stamps = [round(t*1e9) for t in times]
            seq = [2, 4, 6, 8, 10, 12]
        event = dict(t=1., response=.04, screen=1., missed=0, screen_missed=0)
        sample = Sample()
        window = compare["response_window"](sample, event)
        self.assertEqual(len(window), 180)
        self.assertEqual(sorted(set(window)), [0,1,2,3,4])
        self.assertEqual(window[:33], [0]*33)
        self.assertEqual(window[36:74], [2]*38)
        self.assertEqual(window[-1], 4)
        for bad in (dict(screen=2.5), dict(screen_missed=1), dict(missed=1)):
            with self.assertRaises(ValueError):
                compare["response_window"](sample, dict(event, **bad))
        sample.seq = [2, 4, 6, 10, 12, 14]
        with self.assertRaises(ValueError):
            compare["response_window"](sample, event)


if __name__ == "__main__":
    unittest.main()
