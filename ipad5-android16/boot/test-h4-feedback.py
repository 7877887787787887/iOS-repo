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

    def test_trace_is_separate_and_defers_logging(self):
        trace = runpy.run_path(str(HERE / 'h4-launch-trace.py'))
        source = (HERE / "tablet-style/TabletHeader.java").read_text()
        self.assertNotIn("J72PressNs", feedback["header"](source))
        changed = trace["header"](source)
        self.assertEqual(changed.count("tracePress(v, event);"), 1)
        hook = changed.split("public static void tracePress")[1].split("private int dp")[0]
        self.assertIn("getEventTimeNanos()", hook)
        self.assertIn("tree.removeOnPreDrawListener(this)", hook)
        self.assertIn('v.post(() -> android.util.Log.i("J72PressNs"', hook)
        self.assertNotRegex(hook, "get[XY]|getText|toString")
        for ext, (old, new) in trace["PINS"].items():
            self.assertEqual(feedback["PINS"][ext][1], old)
            self.assertNotEqual(old, new)

    def test_wrong_launcher_rejected_before_compilation(self):
        with self.assertRaises(ValueError):
            feedback["feedback_dex"](None, None, b"wrong")
        for suffix, (prior, updated) in feedback["PINS"].items():
            self.assertEqual(prior, feedback["motion"]["DOCK_PINS"][suffix][1])
            self.assertNotEqual(prior, updated)

    def test_concurrent_scan_owns_boundary_offsets_once(self):
        sampler = runpy.run_path(str(HERE / "sample-h4-timeline.py"))
        decoder = runpy.run_path(str(HERE / "read-vm-logd.py"))
        data = b"abaaaaabaaabaa"
        for chunk in (1, 2, 3, 6, 18):
            for key in (b"a", b"aa", b"aaa", b"baaa", b"x"):
                positions = sampler["bounded_offsets"](decoder["literal_offsets"], data, key, 1, chunk=chunk)
                expected = [i for i in range(1,len(data)) if data.startswith(key,i)]
                self.assertEqual(list(positions), expected)

    def test_press_timing_needs_matching_surface_and_display(self):
        trace = runpy.run_path(str(HERE / 'audit-h4-press.py'))
        logs = [[10068, 1336, n+1, 4, f"{n+1} {n+2} {n+3} {n+5}"] for n in (0, 600000000, 1200000000)]
        rows = trace["parse"](logs)
        for bad in (logs[:2], logs + [logs[0]], [[10068, 1, 1, 4, "1 2 3 4"], *logs[1:]],
                    [[10068, 1336, 1, 4, "1 3 2 4"], *logs[1:]]):
            with self.assertRaises(ValueError):
                trace["parse"](bad)
        hwc = [10, 5, 8, 9, 0, 10, 11, 13, "home", []]
        commit = [10, 0x31544b56, 10, 11, 12, 13, 14]
        display = [455, 6, 13, 13, 7, 12, 13]
        surface = [1336, 10068, 113, -1, 0, 0, 0, 0, 5, 5, 13, 4, 0]
        def match(d, s):
            return trace["match"](rows, dict(display=d, surface=s), hwc, commit)
        self.assertEqual(match([display], [surface])["log_seq"], 1)
        for d, surfaces in (([], [surface]), ([display], []), ([display]*2, [surface]),
                            ([display], [surface]*2), ([display], [[2, *surface[1:]]]),
                            ([display], [[*surface[:10], 12, 4, 0]]),
                            ([display], [[*surface[:8], 2, 2, 13, 1, 0]])):
            with self.assertRaises(ValueError):
                match(d, surfaces)

    def test_map_clock_identity_and_timing(self):
        api = runpy.run_path(str(HERE / 'audit-h4-press.py'))
        draw = api["draw_interval"]
        rows = [[1, 1317, 4, 0x305, 0xa20, 1100000, 1200000, 100000, 180000],
                [2, 1317, 4, 0x302, 0xa20, 5100000, 5200000, 3880000, 3900000]]
        result = draw(rows, 1317, 1000000, 5500000, held=False)
        self.assertEqual(result["locked_cpu_ms"], 3.7)
        self.assertEqual(result["locked_ms"], 3.9)
        self.assertTrue(result["fresh"])
        for args in ((1318,1000000,5500000,False), (1317,1200000,5500000,False),
                     (1317,1000000,5100000,False), (1317,1000000,5500000,True)):
            with self.assertRaises(ValueError):
                draw(rows, *args[:3], held=args[-1])
        data = b"".join(api["MAP_EVENT"].pack(api["MAP_TAG"], *r) for r in rows)
        offsets = runpy.run_path(str(HERE / "read-vm-logd.py"))["literal_offsets"]
        self.assertEqual(api["map_records"](data, offsets, 1317), list(map(tuple, rows)))
        with self.assertRaises(ValueError):
            api["map_records"](data, offsets, 1318)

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

    def test_unchanged_content_ignores_bars_and_requires_complete_capture(self):
        class Tour:
            times = [.1, .13, .16, .19, .5, .81]
            seq = [2, 4, 6, 8, 10, 12]
            def frame(self, i):
                rgb = bytearray(384*512*3)
                rgb[20] = rgb[-1] = i
                rgb[48*384*3] = int(i >= 2) + int(i >= 5)
                return rgb
        event = dict(seq=4, missed=0, stop=.9)
        check = compare["longest_content_hold"]
        self.assertAlmostEqual(check(Tour(),event,5), .65)
        cap = Tour()
        cap.stamps = [n*100+30 for n in cap.seq]
        intervals = compare["hold_layers"]
        frames = {n: [n, n//2, n*100, n*100+5, 0, n*100+10, n*100+28, 0,
                      "first" if n == 6 else "second", []] for n in cap.seq}
        commits = {n: [n,0,n*100+20,n*100+25,n*100+30] for n in cap.seq}
        def measure():
            labels = iter(["first", "second", "second"])
            return intervals(cap, dict(event, t=.12, layout_index=5), frames, commits,
                             lambda _: next(labels))
        self.assertEqual(measure(), dict(first_ms=40.,last_ms=690.,hold_ms=650.,frames=3,
                                         layout_ms={"first":30.,"second":620.}))
        frames[8][4] = 1
        with self.assertRaisesRegex(ValueError, "Inconsistent"):
            measure()
        del frames[8]
        with self.assertRaisesRegex(ValueError, "Missing"):
            measure()
        self.assertAlmostEqual(check(Tour(),event,4), .34)
        for bad in (dict(event, stop=.81),dict(event, missed=1)):
            with self.assertRaises(ValueError):
                check(Tour(),bad,5)
        Tour.seq[-1] += 2
        with self.assertRaises(ValueError):
            check(Tour(),event,5)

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
            metrics = {"Settings": {"t": 1., "response": .05, "stop": 1.9}}
            times = [.75, 1., 1.05, 1.9, 3.8]
            def frame(self, i):
                if self.times[i] >= 1.9:
                    raise AssertionError("Read a frame from the next gesture")
                return bytes(384*512*3)
        with self.assertRaisesRegex(ValueError, "No matching app layout"):
            compare["app_screens"](Blank())

    def test_rapid_pair_preserves_stall_and_ends_before_next_touch(self):
        class Sample:
            times = [.4, 1.04, 1.06, 1.74, 2., 2.66]
            stamps = [round(t*1e9) for t in times]
            seq = [2,4,6,8,10,12]
        event = dict(t=1., response=.04, screen=1., missed=0, screen_missed=0, stop=2.7)
        def window(**changes):
            return compare["response_window"](Sample(),dict(event,**changes),rapid=True)
        self.assertEqual(len(window()),126)
        self.assertEqual(window()[36:74],[2]*38)
        self.assertEqual(window()[-1],4)
        for change in (dict(stop=2.59),dict(screen=1.55),dict(screen_missed=1)):
            with self.assertRaises(ValueError):
                window(**change)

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
