"""Check the timing and order of captions independently of FFmpeg."""
from pathlib import Path
import json
import os
import runpy
import struct
import tempfile
import unittest
from unittest.mock import patch

render = runpy.run_path(str(Path(__file__).with_name("render-h4-tour.py")))
actions = ("Apps", "Settings", "Scroll down", "Scroll up", "Home", "Files", "Home", "Clock", "Home")
events = [(action, [(t, 100, 150)], t + .08) for t, action in enumerate(actions, 1)]


class Travel(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.travel = runpy.run_path(str(Path(__file__).with_name("audit-h4-travel.py")))

    def test_steady_or_stalled_can_average_the_same_distance(self):
        steady = list(range(0, 136, 8))
        bad = steady[:]
        bad[5] = bad[4]
        steps = self.travel["steps"]
        self.assertEqual(steps(steady, 8)["mean_error_px"], 0)
        row = steps(bad, 8)
        self.assertEqual((row["ticks"], row["repeated"], row["large"]), (16, 1, 1))
        self.assertEqual(row["mean_error_px"], 1)
        for invalid in (steady[:5], steady[::-1], [0, -1]+steady):
            with self.assertRaises(ValueError):
                steps(invalid, 8)

    def test_video_must_preserve_every_tracked_position(self):
        verify = self.travel["verify"]
        verify([1, 20, 30], [2, 20, 29])
        for bad in ([1, 20], [1, 19, 28]):
            with self.assertRaisesRegex(ValueError, "disagrees"):
                verify([1, 20, 30], bad)

    def test_tracking_only_during_linear_drag(self):
        window = self.travel["window"]
        for y, end, sign in ((397, 138, -1), (130, 410, 1)):
            ref, ticks, direction, expected = window([(2, 182, y), (2.5, 182, end)])
            self.assertEqual((ref, ticks[0], ticks[-1], direction), (117, 126, 142, sign))
            self.assertAlmostEqual(expected, abs(end-y)/30)
        with self.assertRaises(ValueError):
            window([(2, 182, 397), (2.1, 182, 138)])


class VideoCadence(unittest.TestCase):
    def test_packed_swipes_preserve_pixels_and_own_the_frame(self):
        record = runpy.run_path(str(Path(__file__).with_name("record-h4-tour.py")))
        vk = record["vk"]
        delay = record["poll_delay"]
        for seconds, expected in ((-.01,0), (.003,.001), (.0002,.0002)):
            self.assertEqual(delay(seconds), expected)
        for fmt in (b"XR24", b"AR24", b"XB24", b"AB24"):
            header = vk["HEADER"].pack(24,b"J72V",384,512,fmt,1,23000000)
            raw = bytearray(header + bytes([1,2,3,4])*(384*512))
            view = memoryview(raw)
            live = vk["sample"](view)
            packed = vk["sample"](view, packed=True)
            self.assertEqual(live[:-1], packed[:-1])
            raw[:] = bytes(len(raw))
            delayed = vk["rgb_pixels"](packed[2], packed[-1])
            self.assertEqual(live[-1], delayed)
            self.assertEqual(delayed, (b"\3\2\1" if fmt[1:2] == b"R" else b"\1\2\3")*(384*512))
            with self.assertRaises(ValueError):
                vk["rgb_pixels"](packed[2],packed[-1][1:])
            raw[:len(header)] = header
            class Race:
                def __getitem__(self, key):
                    if key.start == len(header):
                        raw[0] += 2
                    return view[key]
            self.assertIsNone(vk["sample"](Race(), packed=True))

    def test_swipe_delivery_is_measured_from_real_moves(self):
        drag = runpy.run_path(str(Path(__file__).with_name("audit-h4-drag.py")))
        capture = drag["spacing"]["tour"]["recorder"]
        check = drag["delivery"]
        moves, acks = [], []
        for j, (label, x, y, to, hold, gap) in enumerate(capture["rapid_route"]()[2:8]):
            n = capture["moves"](y,to,hold)
            points = [(j+hold*i/(n+1),x,round(y+(to-y)*i/n)) for i in range(n+1)]
            moves.append((label, points, j+hold))
            acks.append([t+.0007 for t,x,y in points[1:]])
        data = dict(rapid=True, events=[None]*2+moves+[None]*5)
        self.assertEqual(check(data)["host_deadline_error"]["p95_ms"], 0.)
        self.assertIsNone(check(data)["qmp"])
        data.update(packed_swipe_frames=166, move_ack=acks)
        self.assertEqual(check(data)["moves"], 357)
        self.assertEqual(check(data)["qmp"]["median_ms"], .7)
        for invalid in (dict(packed_swipe_frames=-1), dict(move_ack=acks[1:]), dict(move_ack=None)):
            with self.assertRaises(ValueError):
                check(dict(data,**invalid))
        acks[2][0] = acks[2][1]
        with self.assertRaises(ValueError):
            check(data)

    def test_recent_app_route_and_commit_continuity(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-reopen.py")))
        first = dict(frames=[[0., 2]], guest_ns=[130])
        commits = [[i*2, 0x31544b56, i*100+1, i*100+2, i*100+30, i*100+32, i*100+34]
                   for i in range(1, 7)]
        actions = audit["tour"]["recorder"]["REOPEN"]
        rows = [(name, [(t,x,y)], t+.04)
                for t,(name,x,y,_,_,_) in enumerate(actions,1)]
        data = dict(frames=[[i-.5,i*2+2] for i in range(1,6)], events=rows,
                    guest_ns=[r[4] for r in commits[1:]], quick_contacts=True,
                    reopen=True, duration=5.)
        times = audit["timings"](data, first, commits, commits[:1])
        self.assertEqual(times[1:], render["timeline"](rows, 5.)[0][1:])
        for change in (dict(events=rows[:-1]), dict(events=rows[::-1]), dict(reopen=False),
                       dict(guest_ns=[1,2,3,4,5]), dict(frames=data["frames"][1:])):
            with self.assertRaises(ValueError):
                audit["timings"]({**data, **change}, first, commits, commits[:1])
        with self.assertRaises(ValueError):
            audit["timings"](data, first, commits, commits[1:])

    def test_short_taps_keep_the_same_targets_and_launch_windows(self):
        recorder = runpy.run_path(str(Path(__file__).with_name("record-h4-tour.py")))
        old = recorder["scroll_route"](3)
        new = recorder["quick_contacts"](old)
        self.assertEqual([r[:4] for r in new], [r[:4] for r in old])
        self.assertEqual([r[4] for r in new if r[2] == r[3]], [.04]*6)
        self.assertEqual([r[5] for r in new if r[0].startswith("Scroll ")], [1.1]*6)
        self.assertTrue(all(a[5] == b[5] for a,b in zip(old,new) if not a[0].startswith("Scroll ")))
        self.assertEqual(recorder["scroll_route"](3), old)

    def test_contact_marker_is_never_early_and_disappears_on_release(self):
        motions = [("Swipe", [(.001,10,10),(.008,10,11),(.017,10,12),(.025,10,13)], .05)]
        ass = render["markers"](motions, trails=True, contact_only=True)
        lines = [s for s in ass.splitlines() if s.startswith("Dialogue:")]
        self.assertEqual(len(lines), 2)
        self.assertIn(r"0:00:00.01,0:00:00.03", lines[0])
        self.assertIn(r"\pos(3,5)", lines[0])
        self.assertIn(r"0:00:00.03,0:00:00.05", lines[1])
        self.assertIn(r"\pos(3,9)", lines[1])
        self.assertNotIn(r"\fad", ass)
        self.assertIn(r"\fad", render["markers"](motions))

    def test_precise_guide_uses_contact_time_and_requires_visible_feedback(self):
        starts, _ = render["timeline"](events, 10., at_contact=True)
        self.assertEqual(starts[1:-1], [pts[0][0] for _,pts,_ in events])
        timing = dict(response=.035, screen=.872, missed=0, screen_missed=0)
        def guide():
            return render["guide"](events,10.,at_contact=True,metrics={"Files":timing})
        self.assertIn("Icon  35 ms     Screen  872 ms", guide())
        timing["screen_missed"] = 1
        with self.assertRaises(ValueError):
            guide()

    def test_swipe_cues_follow_input_order_and_require_complete_coverage(self):
        guide = render["guide"]
        result = guide(events, 10., at_contact=True, motion=[58.1, 71.8])
        self.assertLess(result.index("First movement  58 ms"), result.index("First movement  72 ms"))
        self.assertNotIn("First movement", guide(events, 10., at_contact=True))
        for bad in ([], [45], [45, 54, 45], [0, 35], [35, float("nan")], [12000, 63]):
            with self.assertRaises(ValueError):
                guide(events, 10., at_contact=True, motion=bad)
        with self.assertRaises(ValueError):
            guide(events, 10., motion=[55, 66])

    def test_rapid_contacts_are_real_time_and_reject_waits_or_omissions(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-tour.py")))
        capture = audit["recorder"]
        route = capture["rapid_route"]()
        slow = capture["quick_contacts"](capture["scroll_route"](3))
        self.assertEqual([g[:5] for g in route], [g[:5] for g in slow])
        self.assertLess(sum(g[5] for g in route), 15)
        events, t = [], .25
        for label,x,y,end,hold,gap in route:
            n = 0 if y == end else capture["moves"](y,end,hold)
            pts = [(t+hold*i/(n+1),x,round(y+(end-y)*i/max(1,n))) for i in range(n+1)]
            events.append((label,pts,t+hold))
            t += gap
        data = dict(frames=[(.01,2),(t,4)], duration=28., quick_contacts=True,
                    rapid=True, scroll_pairs=3, events=events)
        def check(**changes):
            return audit["timings"]({**data,**changes}, stock_drawer=True, settings_x=118)
        self.assertEqual(len(check()), 15)
        for change in (dict(quick_contacts=False), dict(events=events[:-1]), dict(rapid=1)):
            with self.assertRaises(ValueError):
                check(**change)
        label,pts,up = events[-1]
        events[-1] = (label,[(pts[0][0]+.15,302,498)],up+.15)
        with self.assertRaisesRegex(ValueError,"rapid gesture timing"):
            check()

    def test_short_traces_keep_the_rapid_gestures_but_cannot_count_as_rapid(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-tour.py")))
        capture = audit["recorder"]
        route = capture["rapid_route"](trace=True)
        settled = capture["rapid_route"](trace=True, settled=True)
        self.assertEqual([(a[0], b[-1]) for a,b in zip(route,settled,strict=True) if a != b],
                         [("Scroll down", 2.5)])
        late = capture["rapid_route"](trace=True, settled=True, late_scan=True)
        self.assertEqual([(a[0], b[-1]) for a,b in zip(route,late,strict=True) if a != b],
                         [("Scroll down", 2.8)])
        fast = capture["rapid_route"]()
        events, t = [], .25
        for trial, original in zip(route, fast, strict=True):
            self.assertEqual(trial[:5],original[:5])
            label,x,y,end,hold,gap = trial
            self.assertEqual(gap, 1.9 if label.startswith("Scroll ") else original[5])
            n = 0 if y == end else capture["moves"](y,end,hold)
            pts = [(t+hold*i/(n+1),x,round(y+(end-y)*i/max(1,n))) for i in range(n+1)]
            events.append((label,pts,t+hold))
            t += gap
        data = dict(frames=[(.01,2),(t,4)], duration=28., quick_contacts=True,
                    short_trace=True, timeline=[{}]*6, scroll_pairs=3, events=events)
        def check(**changes):
            return audit["timings"]({**data,**changes}, stock_drawer=True, settings_x=118)
        self.assertEqual(len(check()), 15)
        for change in (dict(rapid=True), dict(settled_trace=True), dict(late_scan=True), dict(timeline=[{}]*5), dict(short_trace=False,rapid=True)):
            with self.assertRaises(ValueError):
                check(**change)

    def test_static_home_burst(self):
        frames = [(0.000016, 348), (0.018316, 350), (0.033084, 352)]
        guest = [26905542983, 26940151909, 26956596760]
        with self.assertRaises(ValueError):
            render["paced_slots"](frames, guest)
        self.assertEqual(render["home_slots"](frames, guest), [0, 2, 3])
        self.assertEqual(frames[0][0], 0.000016)
        with self.assertRaises(ValueError):
            render["home_slots"]([(0.017, 348)] + frames[1:], guest)
        with self.assertRaises(ValueError):
            render["home_slots"](frames + [(0.0332, 354)], guest + [26956646760])

    def test_host_jitter_preserves_each_scroll_frame_and_real_stall(self):
        frames = [(t/1000, 2*i) for i,t in enumerate([1,16,34,49,83,101],1)]
        guest = [1_000_000_000 + round(i*1e9/60) for i in (0,1,2,3,5,6)]
        slots = render["paced_slots"](frames, guest)
        self.assertEqual(slots, [1,2,3,4,6,7])
        for (t,_), slot in zip(frames,slots):
            self.assertLessEqual(t*60, slot)
            self.assertLess(slot-t*60, 2)

    def test_refuses_missing_stamps_or_unrepresentable_bursts(self):
        frames = [(.001,2),(.002,4),(.003,6)]
        for stamps in ([], [1,2], [1,2,2], [1,-4,5], [1,2,3]):
            with self.assertRaises(ValueError):
                render["paced_slots"](frames, stamps)


class CanvasMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.api = runpy.run_path(str(Path(__file__).with_name("audit-h4-canvas-map.py")))

    @staticmethod
    def events(held=True):
        return [(1, 101, 7, 0x311 if held else 0x305, 0xa20,
                 9990000, 10000000, 7990000, 8000000),
                (2, 101, 7, 0x312 if held else 0x302, 0xa20,
                 21000000, 21001000, 17000000, 17001000)]

    def test_find_aligned_events_for_process(self):
        record = self.api["EVENT"]
        self.assertEqual(record.size, 64)
        a, b = self.events()
        mem = b"".join(record.pack(self.api["TAG"], *row) for row in (a, b))
        offsets = lambda *_: [0, 1, 64, 128]
        self.assertEqual(list(self.api["entries"](mem, 101, offsets)), [a, b])
        self.assertEqual(list(self.api["entries"](mem, 102, offsets)), [])

    def test_measure_and_enforce_mode(self):
        for mode, other in (("hold", "trace"), ("trace", "hold")):
            pairs, missing = self.api["pair"](self.events(mode == "hold"), 101)
            self.assertFalse(missing)
            posts = [(1, 21201000)]
            report = self.api["summarize"](pairs, posts, mode)
            self.assertEqual(report["ms"]["locked"]["median"], 11)
            self.assertEqual(report["ms"]["thread_cpu"]["median"], 9)
            self.assertEqual(report["new_mappings"], int(mode == "trace"))
            for bad, which in ((posts, other), (posts * 2, mode),
                               (posts + [(2, 30000000)], mode)):
                with self.assertRaises(ValueError):
                    self.api["summarize"](pairs, bad, which)

    def test_live_canvas_snapshot_retains_only_expected_producers(self):
        records = self.api["EVENT"]
        a, b = self.events()
        raw = b"".join(records.pack(self.api["TAG"], *r)
                       for r in (a, b, (3, 999, *a[2:])))
        surfaces = [[101, 1000], [999, 10123]]
        rows = self.api["capture"](raw, surfaces, lambda *_: [0, 1, 64, 128, 192])
        self.assertEqual(rows, [list(a), list(b)])
        sample = dict(canvas=rows, surface=surfaces, last_frame_ns=21100000)
        get = self.api["snapshot_rows"]
        self.assertEqual(get([{}, sample], 101), [a, b])
        for bad in ([sample, sample], [dict(sample, surface=[])], [dict(sample, canvas=[])],
                    [dict(sample, canvas=[list(a), [*b[:6], 300000000, *b[7:]]])]):
            with self.assertRaises(ValueError):
                get(bad, 101)
        with self.assertRaises(ValueError):
            get([sample], 999)

    def test_reject_conflicting_pairs_and_partial_history(self):
        a, b = self.events()
        for bad in ([a], [b], [a, (2, 101, 8, *b[3:])], [a, b, self.events(False)[0]],
                    [a, self.events(False)[1]], [a, (*b[:-2], 20000000, 20000001)]):
            with self.assertRaises(ValueError):
                self.api["pair"](bad, 101)
        self.assertEqual(self.api["pair"]([a, b, (3, *a[1:])], 101)[1], [3])

    def test_settings_draws_use_guest_clock_and_exclude_preceding_unlock(self):
        measure = self.api["window_draws"]
        rows = [(2, 0, 100), (4, 0, 200), (6, 0, 300)]
        window = dict(first_sequence=2, last_sequence=6, commits=3)
        one = (1, 7, False, True, 5, 30, 8, 10)
        two = (3, 8, False, True, 5, 20, 8, 10)
        self.assertEqual(measure({100:one, 150:one, 300:two}, rows, window)["draws"], 2)
        for bad in ({160:one}, {150:two, 270:one}, {150:one, 260:(3,8,False,False,*two[4:])}):
            with self.assertRaisesRegex(ValueError, "Canvas activity"):
                measure(bad, rows, window)
        for bad in (rows[:2], rows+rows[:1], [rows[0], (4,0,100), rows[2]]):
            with self.assertRaisesRegex(ValueError, "Canvas window"):
                measure({150:one, 260:two}, bad, window)

    def test_duplicate_surface_needs_unique_unlock(self):
        pairs, _ = self.api["pair"](self.events(), 101)
        row = [101, 1000] + [0]*6 + [21201000, 0, 4, 0, 0]
        check = self.api["corroborate"]
        self.assertEqual(check([row, row], pairs), [row])
        for other, events in ((row, {}), (row, {**pairs, 21001001: ()}),
                              (row[:-1] + [2], pairs)):
            with self.assertRaises(ValueError):
                check([row, other], events)


class FrameTimeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-timeline.py")))
        cls.sample = runpy.run_path(str(Path(__file__).with_name("sample-h4-timeline.py")))

    def test_arm64_frame_offsets_and_limits(self):
        mem = bytearray(32768)
        pos = 512
        tag = self.sample["THRESHOLDS"]
        mem[pos:pos+len(tag)] = tag
        decode = self.sample["decode"]
        struct.pack_into("<9q", mem, pos-88, 194, 101, 107, 107, 0, 102, 105, 108, 0)
        self.assertEqual(decode(mem, pos, 99, 110), ("display", (194, 101, 107, 107, 102, 105, 108)))
        self.assertIsNone(decode(mem, pos, 106, 110))
        self.assertIsNone(decode(mem, pos, 99, 107))
        base = pos - 168
        struct.pack_into("<qiii", mem, base, -1, 0, 1259, 1000)
        struct.pack_into("<iii", mem, base+72, 112, 0, 2)
        struct.pack_into("<8q", mem, base+88, 0, 0, 0, 0, 0, 101, 108, 100)
        struct.pack_into("<q", mem, base+200, 101)
        struct.pack_into("<q", mem, base+320, 87)
        mem[base+336] = 1
        row = (1259, 1000, 112, -1, 0, 0, 0, 0, 101, 101, 108, 100, 87)
        self.assertEqual(decode(mem, pos, 99, 110), ("surface", row))
        for index in (76, 168, 201, 208, 336):
            mem[base+index] ^= 1
            self.assertIsNone(decode(mem, pos, 99, 110))
            mem[base+index] ^= 1
        for boundary in (16384-160, 16384+152):
            other = bytearray(len(mem))
            other[boundary-168:boundary+169] = mem[base:base+337]
            self.assertIsNone(decode(other, boundary, 99, 110))

    def example(self):
        p = self.audit["PERIOD"]
        d, s, frames = [], [], []
        latch = 0
        for i, target in enumerate((p*12, p*13, p*15)):
            pred = target - p + 1000000
            wake = pred + 100000
            post = pred - (p-2000000 if i == 2 else 3000000)
            d.append([300+i, pred, target, target, wake, wake+5200000, target+100])
            s.append([1259, 1000, 112, -1, 0, 0, 0, 0, post, post, target+100, post-100000, latch])
            frames.append([40+2*i, wake+450000, wake+5000000, target, target+90000])
            latch = wake + 150000
        return dict(display=d, surface=s), frames

    def test_short_trace_rechecks_the_idle_period_before_each_following_contact(self):
        sample, frames = self.example()
        keys = ("down", "up", "down2", "up2", "down3", "up3")
        data = dict(events=[], frames=[], timeline=[], short_trace=True)
        records, history, rows = {}, [], {}
        for i,key in enumerate(keys):
            start = 1+i*1.9
            data["events"].append(("Scroll "+key, [[start,100,120]], start+.52))
            for seq,validate,done,request,flip in frames:
                order = seq+i*6
                offset = i*1000000000
                data["frames"].append((start+.01*(seq-39),order))
                history.append([order, 0, done+offset-1, 0, done+offset, 0, flip+offset])
                records[order] = (validate+offset,0,0,done+offset-1,done+offset,request+offset)
            rows[key] = dict(drm=dict(first_sequence=40+i*6,last_sequence=44+i*6))
            points = dict(display=[[v if j==0 else v+offset for j,v in enumerate(row)]
                                   for row in sample["display"]],
                          surface=[[v+offset if j>=8 and v else v for j,v in enumerate(row)]
                                   for row in sample["surface"]])
            data["timeline"].append(dict(**points,after_contact_s=.86,scan_s=.33,last_frame_ns=history[-1][4]))
        data["events"].append(("Home", [[1+6*1.9, 20,30]],13.))
        data["frames"].append((12.6,76))
        def verify():
            return self.audit["join"](data,rows,history,keys,records,1259)
        self.assertEqual(verify()["swipes"]["up3"]["matched_posts"], 3)
        data["frames"].pop()
        with self.assertRaisesRegex(ValueError, "Unobserved presentation"):
            verify()
        data["frames"].append((12.6,76))
        for k,v in (("after_contact_s",.5),("scan_s",.6),("last_frame_ns",1)):
            first = data["timeline"][0]
            saved, first[k] = first[k], v
            with self.assertRaisesRegex(ValueError, "idle time"):
                verify()
            first[k] = saved
        data["events"][1][1][0][0] = 2.68
        with self.assertRaisesRegex(ValueError, "idle time"):
            verify()

    def test_gap_draw_uses_only_the_matching_post_and_both_clocks(self):
        sample, frames = self.example()
        reader = runpy.run_path(str(Path(__file__).with_name("audit-h4-canvas-map.py")))
        pairs = {s[8]-207000: (2*i+1, 1, False, True, 0, draw, cpu, 0)
                 for i, (s, draw, cpu) in enumerate(zip(sample["surface"],
                      (31000000, 20000000, 29906000), (25000000, 9000000, 13195000)))}
        report = self.audit["analyze"](sample, frames, 1259, (reader, pairs, "hold"))
        self.assertEqual(report["gaps"][0]["draw"], dict(
            locked_ms=29.906, thread_cpu_ms=13.195, wall_minus_cpu_ms=16.711, unlock_to_post_ms=.207))
        self.assertIsNone(self.audit["draw_at_post"](reader, pairs, 1))
        post = sample["surface"][-1][8]
        pairs[post-1] = pairs[post-207000]
        with self.assertRaises(ValueError):
            self.audit["draw_at_post"](reader, pairs, post)

    def test_linked_gap_uses_predicted_wake_and_prior_latch(self):
        sample, frames = self.example()
        report = self.audit["analyze"](sample, frames, 1259)
        self.assertEqual(report["matched_posts"], 3)
        self.assertEqual(report["median_wake_to_latch_ms"], .15)
        self.assertEqual(report["gaps"][0]["post_minus_nominal_ms"], 2.)
        self.assertEqual(report["gaps"][0]["seq"], 44)

    def test_only_unique_complete_or_zero_padded_presentation_copies_coalesce(self):
        comp = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))
        entries = comp["entries"]
        page = b"".join(comp["ENTRY"].pack(comp["MAGIC"], i+1, 1, 2, 0, 3, 4, 5)
                        for i in range(256))
        single = entries(page)
        self.assertEqual(len(single), 256)
        self.assertEqual(entries(page + bytes(16384) + page), single)
        prefix = page[:212*64] + bytes(44*64)
        self.assertEqual(entries(page + prefix), single)
        self.assertEqual(entries(prefix + page), single)
        for index in (16, 211*64+33, 212*64+9, 16383):
            changed = bytearray(prefix)
            changed[index] ^= 1
            with self.assertRaisesRegex(ValueError, "Ambiguous HWC history"):
                entries(page + changed)
        with self.assertRaisesRegex(ValueError, "Ambiguous HWC history"):
            entries(prefix + prefix)
        for second in (page[:-64], page[:64], bytes(64)+page, page[:-1]+b"\x01",
                       bytes(64)+page[64:]):
            with self.assertRaisesRegex(ValueError, "Ambiguous HWC history"):
                entries(page + second)
        with self.assertRaisesRegex(ValueError, "Ambiguous HWC history"):
            entries(page[:64] + page[:64] + page[128:])

    def test_only_unique_complete_or_zero_padded_layout_copies_coalesce(self):
        layouts = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))["layouts"]
        page = b"".join(struct.pack("<8sQ8I4i", b"H4LAYER1", i//3+1, i%3, *([1]*11))
                        for i in range(256))
        single = layouts(page)
        self.assertEqual(len(single[1]), 3)
        self.assertEqual(layouts(page + bytes(16384) + page), single)
        for index in (0, 16, 16383):
            conflict = bytearray(page)
            conflict[index] ^= 1
            self.assertGreater(len(layouts(page + conflict)[1]), 3)
        self.assertEqual(len(layouts(page + page[:-64])[1]), 6)
        self.assertEqual(len(layouts(page[:192] + page[:192])[1]), 6)
        prefix = page[:232*64] + bytes(24*64)
        self.assertEqual(layouts(prefix + page), single)
        self.assertEqual(layouts(page + prefix), single)
        self.assertEqual(len(layouts(prefix + prefix)[1]), 6)
        second = page[:-1] + b"\x01"
        self.assertEqual(len(layouts(page + prefix + second)[1]), 9)
        for index in (16, 231*64+41, 232*64+7, 16383):
            changed = bytearray(prefix)
            changed[index] ^= 1
            self.assertEqual(len(layouts(page + changed)[1]), 6)

    def test_invalid_process_layer_clock_or_cross_run_history(self):
        for kind, col in (("surface", 0), ("surface", 2), ("surface", 10), ("surface", 12),
                          ("display", 3), ("display", 4), ("display", 6)):
            sample, frames = self.example()
            sample[kind][1][col] = 0
            with self.assertRaises(ValueError):
                self.audit["analyze"](sample, frames, 1259)
        for kind in ("surface", "display"):
            sample, frames = self.example()
            sample[kind].append(sample[kind][0])
            with self.assertRaises(ValueError):
                self.audit["analyze"](sample, frames, 1259)


class ColdTour(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cold = runpy.run_path(str(Path(__file__).with_name("verify-h4-cold-tour.py")))
        cls.recorder = runpy.run_path(str(Path(__file__).with_name("record-h4-tour.py")))

    def test_tile_probe_cannot_use_a_different_route_or_disable_other_checks(self):
        for opts, reason in ((dict(probe690=True, probe706=True), "single graphics probe"),
                             (dict(probe706=True), "keyboard verification"),
                             (dict(probe706=True, keyboard=True), "transition verification"),
                             (dict(probe706=True, keyboard=True, transitions=True), "Home compositor")):
            with self.assertRaisesRegex(ValueError, reason):
                self.cold["audit"](None, None, **opts)

    def test_raw_boot_and_navigation_must_match_the_same_commit_history(self):
        link = self.cold["link_frames"]
        boot = dict(frames=[[1., 2]], guest_ns=[123])
        tour = dict(frames=[[0., 6]], guest_ns=[234])
        history = [[2, 0, 0, 0, 123], [6, 0, 0, 0, 234]]
        link(boot, tour, history)
        for invalid in (history[:1], history * 2, [history[0], [6, 0, 0, 0, 235]]):
            with self.assertRaises(ValueError):
                link(boot, tour, invalid)
        with self.assertRaises(ValueError):
            link(tour, boot, history)

    def test_no_longer_wait_or_reduced_input_rate_before_motion(self):
        verify = self.cold["verify_route"]
        due = 1.7
        events = []
        for label, x, y, end, hold, duration in self.recorder["scroll_route"](3):
            count = self.recorder["moves"](y, end, hold) if y != end else 0
            events.append((label, [(due, x, y)] * (count+1), due+hold))
            due += duration
        data = dict(events=events, scroll_pairs=3, duration=due)
        verify(data, self.recorder)
        with self.assertRaises(ValueError):
            verify(dict(data, scroll_pairs=1), self.recorder)
        steps = events[2][1]
        steps[0] = (steps[0][0]+15.2, steps[0][1], steps[0][2])
        with self.assertRaises(ValueError):
            verify(data, self.recorder)
        steps.pop(0)
        with self.assertRaises(ValueError):
            verify(data, self.recorder)

    def test_strict_boot_deadline_and_full_motion_required(self):
        boot = dict(home=18.7, boot_checked=19.4, focus=19.9, duration=20.)
        tour = dict(frames=[[0., 200]], events=events)
        row = dict(black_frames=0, changes=29, missed_captures=0, first_change_ms=60.,
                   max_gap_without_capture_loss_ms=17., guest_changes_per_s=59.7, drm=dict(commits=30))
        rows = {key: dict(row) for key in self.cold["SWIPES"]}
        rows["drawer"] = dict(black_frames=0, first_ms=1200.)
        comp = dict({key: dict(commits=30) for key in self.cold["SWIPES"]}, direct=True)
        summarize = self.cold["summarize"]
        self.assertEqual(summarize(boot, tour, rows, comp)["drawer_s"], 22.2)
        for bad in (dict(focus=30., duration=30.), dict(boot_checked=20.), dict(focus=19.)):
            with self.assertRaises(ValueError):
                summarize(dict(boot, **bad), tour, rows, comp)
        for bad in (dict(missed_captures=1), dict(black_frames=1), dict(drm=dict(commits=29))):
            with self.assertRaises(ValueError):
                summarize(boot, tour, dict(rows, up3=dict(row, **bad)), comp)


class GuidedTour(unittest.TestCase):
    def test_adjust_trim_without_changing_speed_or_inventing_frames(self):
        short = runpy.run_path(str(Path(__file__).with_name("render-h4-swipes.py")))
        data = dict(duration=24., frames=[], events=[], scroll_pairs=3)
        rows = {}
        for i, key in enumerate(short["KEYS"]):
            t, seq = 4*i + 1, 8*i + 2
            data["events"].append(("Scroll up" if i % 2 else "Scroll down", [(t, 0, 0)], t+.5))
            data["frames"].extend([(t-.8, seq-2), (t+.101, seq), (t+.115, seq+2), (t+.7, seq+4)])
            rows[key] = dict(black_frames=0, missed_captures=0, changes=3,
                             drm=dict(first_sequence=seq, last_sequence=seq+4),
                             guest_changes_per_s=5., max_gap_without_capture_loss_ms=585.)
        clips = short["segments"](data, rows)
        stamps = [t for t, _ in data["frames"]]
        self.assertNotIn(1, short["indices"](stamps, clips[0][0]))
        adjusted, counts = short["align"](data, rows, clips, True)
        self.assertEqual(counts, [(3, 3)] * 6)
        for i, (clip, new) in enumerate(zip(clips, adjusted, strict=True)):
            self.assertLessEqual(abs(new[0] - clip[0]), 1/120)
            self.assertEqual(clip[1:], new[1:])
            selected = short["indices"](stamps, new[0])
            self.assertEqual(len(selected), 120)
            self.assertEqual(sorted(set(selected)), list(range(4*i, 4*i+4)))
        data["frames"][3] = (1.116, 6)
        with self.assertRaises(ValueError):
            short["align"](data, rows, clips, True)

    def test_swipe_clips_never_hide_a_missed_capture_or_truncate_motion(self):
        short = runpy.run_path(str(Path(__file__).with_name("render-h4-swipes.py")))
        data = dict(duration=24., frames=[], events=[], scroll_pairs=3)
        rows = {}
        for i, key in enumerate(short["KEYS"]):
            t, seq = 4*i + 1, 6*i + 2
            data["events"].append(("Scroll up" if i % 2 else "Scroll down", [(t, 0, 0)], t+.5))
            data["frames"].extend([(t+.1, seq), (t+.4, seq+2), (t+.7, seq+4)])
            rows[key] = dict(black_frames=0, missed_captures=0, changes=3,
                             drm=dict(first_sequence=seq, last_sequence=seq+4),
                             guest_changes_per_s=10/3, max_gap_without_capture_loss_ms=300.)
        clips = short["segments"](data, rows)
        self.assertEqual(len(clips), 6)
        self.assertEqual(short["captions"](clips).count("3.33 FPS"), 6)
        rows["down"]["missed_captures"] = 1
        with self.assertRaises(ValueError):
            short["segments"](data, rows)
        rows["down"]["missed_captures"] = 0
        data["frames"][2] = (2.5, 6)
        with self.assertRaises(ValueError):
            short["segments"](data, rows)

    def test_three_scroll_pairs_use_the_recorded_chapter_times(self):
        repeated = actions[:2] + actions[2:4] * 3 + actions[4:]
        rows = [(a, [(t, 100, 150)], t + .08) for t, a in enumerate(repeated, 1)]
        self.assertIn("13  /  13", render["guide"](rows, 15))
        chapters = render["chapters"](rows, 15, 20)
        self.assertIn("START=2765\nEND=2865\ntitle=Final scroll up", chapters)
        self.assertEqual(chapters.count("[CHAPTER]"), 15)
        with self.assertRaises(ValueError):
            render["guide"](rows[:5] + rows[6:], 15)

    def test_first_launch_tip_and_boot_offset(self):
        cold = [*events[:2], ("Done", [(2.5, 261, 448)], 2.57), *events[2:]]
        boot = dict(duration=24.125, frames=[[7.8, 2], [23.1, 4]], home=23.1, focus=24.12)
        self.assertEqual(render["boot_timeline"](boot), 24.125)
        guide = render["guide"](cold, 11, boot)
        self.assertIn("Dismiss the taskbar tip", guide)
        self.assertIn("Home visible at 23.10 s", guide)
        self.assertIn("10  /  10", guide)
        self.assertIn("0:00:26.62", render["markers"](cold, offset=24.125))
        self.assertIn("title=Cold boot", render["chapters"](cold, 11, 24.125))
        self.assertIn("Scrolling", render["wide_guide"](cold, 11))
        self.assertEqual(render["stamp"](63.25), "0:01:03.25")
        for bad in (dict(boot, focus=22), dict(boot, duration=21),
                    dict(boot, home=22), dict(boot, frames=[[7.8, 4], [23.1, 2]])):
            with self.assertRaises(ValueError):
                render["boot_timeline"](bad)

    def test_first_boot_visual_record_is_separate_from_focus(self):
        points = [(24 + n * .015, 192, 410 - 16*n) for n in range(21)]
        swipe = ("Swipe", points, 24.315)
        boot = dict(trial="638", duration=27., locked=22., boot_checked=19.8,
                    home=26.5, frames=[(7, 2), (22., 4), (26.5, 6)], events=[swipe])
        self.assertEqual(render["keyguard_timeline"](boot), 27.)
        self.assertIn("Lock screen", render["guide"](events, 11, boot))
        with self.assertRaises(KeyError):
            render["boot_timeline"](boot)
        for bad in (dict(boot, events=[]), dict(boot, locked=21.),
                    dict(boot, boot_checked=24.1), dict(boot, events=[swipe, swipe]),
                    dict(boot, events=[("Swipe", points[:-1], 24.315)]),
                    dict(boot, events=[("Swipe", points, 27.)]), dict(boot, home=26.)):
            with self.assertRaises(ValueError):
                render["keyguard_timeline"](bad)

    def test_preinit_timeout_keeps_only_anchored_storage_markers(self):
        trace = runpy.run_path(str(Path(__file__).with_name("record-h4-keyguard.py")))["storage_trace"]
        anchor = b"\xff\xff?Run /j72t-preinit as init process"
        tag = b"\xff\xff?J72t Android: "
        ring = (anchor + tag + b"image-check\0" + b"J72t Android: attach-data\0" +
                tag + b"restore-templates\0" + tag + b"image-mounts-other\0" +
                tag + b"failed-attach-data\0" + b"\0"*524288 + tag + b"preinit-cleanup")
        self.assertEqual(trace(tag + b"image-mounts\0" + ring),
                         ["image-check", "restore-templates", "failed-attach-data"])
        self.assertEqual(trace(ring + anchor), [])
        self.assertEqual(trace(tag + b"image-check"), [])

    def test_keyguard_swipe_releases_on_capture_error(self):
        api = runpy.run_path(str(Path(__file__).with_name("record-h4-keyguard.py")))
        calls = []

        def capture(_, name, events):
            self.assertEqual(name, "input-send-event")
            calls.extend(events)

        def broken(_):
            raise RuntimeError("capture stopped")

        with patch.dict(api["swipe"].__globals__, command=capture):
            with self.assertRaisesRegex(RuntimeError, "capture stopped"):
                api["swipe"](None, lambda: 24., broken)
        self.assertEqual([e["data"]["down"] for e in calls if e["type"] == "btn"], [True, False])
        self.assertFalse(api["lock_screen"]("AR24", bytes(384*512*3)))

    def test_scroll_labels_follow_input(self):
        fast = [("Apps", [(.25, 184, 392)], .41), *events[1:]]
        starts, _ = render["timeline"](fast, 11)
        self.assertEqual(starts[:2], [0., .125])
        self.assertEqual(fast[0][1][0][0], .25)
        captions = render["guide"](events, 11)
        self.assertIn("PlayResY: 1200", captions)
        self.assertIn("J72t VM", captions)
        self.assertEqual(captions.count("Return home"), 3)
        self.assertIn("0:00:02.65,0:00:03.65", next(line for line in captions.splitlines()
                                                    if line.endswith("Scroll down")))
        self.assertIn("0:00:08.65,0:00:11.00", next(line for line in captions.splitlines()
                                                    if line.endswith("09  /  09")))

    def test_wide_tour(self):
        cues = render["wide_guide"](events, 11)
        self.assertIn("PlayResX: 1920", cues)
        self.assertIn("PlayResY: 1080", cues)
        self.assertEqual(cues.count("Return home"), 3)
        for i, line in enumerate([r for r in cues.splitlines() if r.endswith("Scrolling")]):
            self.assertIn(r"\b1" if i in (3, 4, 5) else r"\b0", line)
        self.assertEqual(cues.count("Scrolling"), 10)
        self.assertIn("0:00:02.65,0:00:03.65", next(r for r in cues.splitlines() if r.endswith("Scroll down")))

    def test_chapters_align_with_captions(self):
        chapters = render["chapters"](events, 11)
        self.assertTrue(chapters.startswith(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/100\nSTART=0\n"))
        self.assertEqual(chapters.count("[CHAPTER]"), 10)
        self.assertIn("START=265\nEND=365\ntitle=Scroll down\n", chapters)
        self.assertTrue(chapters.endswith("START=865\nEND=1100\ntitle=Return home\n"))
        # An early swipe now shortens the caption lead. The opening
        # chapter must still survive rounding to centiseconds.
        fast = render["chapters"]([("Apps", [(.351, 100, 150)], .4), *events[1:]], 11)
        self.assertIn("START=0\nEND=18\n", fast)
        with self.assertRaises(ValueError):
            render["chapters"]([("Apps", [(.001, 100, 150)], .4), *events[1:]], 11)

    def test_guided_swipe_uses_recorded_points_only(self):
        swipe = ("Scroll down", [(1., 182, 397), (1.08, 182, 352), (1.15, 182, 310)], 1.2)
        inputs = [swipe, events[2]]
        marked = render["markers"](inputs, trails=True)
        segments = [line for line in marked.splitlines() if line.startswith("Dialogue: 0,")]
        self.assertEqual(len(segments), 2)
        self.assertIn("0:00:01.08,0:00:01.32", segments[0])
        self.assertTrue(segments[0].endswith("m 364 794 l 364 704"))
        self.assertTrue(segments[1].endswith("m 364 704 l 364 620"))
        self.assertNotIn("Dialogue: 0,", render["markers"](inputs))

    def test_wrong_tour_rejected(self):
        for data, end in [(events[:-1], 11), (events[::-1], 11), (events, 8)]:
            with self.assertRaises(ValueError):
                render["guide"](data, end)


class TourAudit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-tour.py")))

    def test_dark_gap_excludes_system_bars_and_keeps_blue(self):
        black = self.audit["black"]
        header = b"\xff" * 40 * 1152
        footer = b"\xff" * 52 * 1152
        self.assertTrue(black(header + bytes(420 * 1152) + footer))
        self.assertFalse(black(b"\x1a\x23\x7e" * 384 * 512))

    def test_timing_capture_reads_only_stable_records(self):
        api = self.audit["recorder"]
        base = api["vk"]["OFFSET"]
        row = struct.pack("<II5Q", 2, 0x31544b56, 1, 2, 3, 4, 5)
        switch = struct.pack("<4IQ", 2, 1, 0, 0x31574b56, 500)
        samples = iter([row * 2, row, switch, switch])
        def read(offset, size):
            self.assertIn((offset - base, size), ((0xd0000, 2048 * 48), (0xf0000, 2048 * 24)))
            return next(samples).ljust(size, b"\0")
        with tempfile.TemporaryDirectory() as d, patch.dict(os.environ, J72T_VM_PANEL_TIMING="1",
                                                            J72T_VM_PREFETCH="1"):
            api["save_timing"](Path(d), read)
            self.assertEqual(json.loads((Path(d) / "commits.json").read_text()),
                             [[2, 0x31544b56, 1, 2, 3, 4, 5]])
            self.assertEqual(json.loads((Path(d) / "switches.json").read_text()),
                             [[2, 1, 0, 0x31574b56, 500]])
            with self.assertRaisesRegex(ValueError, "Short VKMS"):
                api["save_timing"](Path(d), lambda off, size: b"")
            with self.assertRaisesRegex(ValueError, "Missing VKMS"):
                api["save_timing"](Path(d), lambda off, size: bytes(size))
            os.environ["J72T_VM_PANEL_TIMING"] = "0"
            api["save_timing"](Path(d), lambda *_: self.fail("Unexpected RAM read"))

    def test_drm_timing_includes_uncaptured_commit(self):
        profile = self.audit["commit_profile"]
        rows = [[i * 2, 0x31544b56, *(i * 50000000 + j * 1000000 for j in range(5))]
                for i in range(1, 4)]
        args = ([(1., 2), (1.1, 6)], [52000000, 152000000], 0, 1)
        result = profile(rows, *args)
        self.assertEqual(result["commits"], 3)
        self.assertEqual((result["first_sequence"], result["last_sequence"]), (2, 6))
        self.assertEqual(result["ms"]["submit_interval"]["median"], 50)
        self.assertEqual(result["ms"]["after_flip_to_submit"]["median"], 46)
        self.assertEqual(result["ms"]["preview_copy"]["maximum"], 1)
        for bad in (rows[::2], rows + rows[:1], [], None, [None], [row[:-1] for row in rows]):
            with self.assertRaises(ValueError):
                profile(bad, *args)
        for column, value in ((0, 3), (1, 1), (2, 0), (4, 52123456), (6, 1)):
            altered = [row.copy() for row in rows]
            altered[0][column] = value
            with self.assertRaises(ValueError):
                profile(altered, *args)

    def test_display_gaps_distinguish_requested_and_flip_intervals(self):
        gaps = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))["refresh_gaps"]
        timeline = [(2, 10, 11), (4, 43, 44), (6, 59, 77), (8, 92, 93)]
        frames = [(k, want*1000000, flip*1000000) for k, want, flip in timeline]
        self.assertEqual(gaps(frames), dict(intervals=3, requested=[4, 8], flip=[4, 6], flip_only=[6]))
        self.assertIsNone(gaps([(2, 0, 1), (4, 1, 2)]))
        for bad in (frames[::2], [(2, 1, 1), (4, 1, 2)], [(2, 1, 2), (4, 2, 1)]):
            with self.assertRaises(ValueError):
                gaps(bad)

    def test_direct_taskbar_and_home_routes(self):
        api = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))
        def profile(planes):
            return [(z, len(planes) << 16 | 2, 2160 if h == 2400 else 1536, h,
                     int.from_bytes(fmt, "little"), 8704 if h == 2400 else 6144, blend,
                     59 if h == 2400 else 25, 0, y, 1536, min(2048, y+h))
                    for z, (fmt, h, y, blend) in enumerate(planes)]
        main = (b"XB24", 2048, 0, 1)
        status = (b"AB24", 48, 0, 2)
        bar = (b"AB24", 268, 1780, 2)
        layers = {1: profile([(b"AB24", 2048, 0, 1)]),
                  2: profile([main, status, (b"AB24", 234, 1814, 2)]),
                  3: profile([main, status, bar]),
                  4: profile([(b"AB24", 2400, 0, 2), (b"AB24", 2048, 0, 2), status, bar])}
        commits = [[i*2, 0x31544b56, *(i*10000000+j for j in range(5))] for i in layers]
        records = {i: (t-4000000, t-2, 0, t-1, t+1, t+5)
                   for i, (_, _, t, *_) in enumerate(commits, 1)}
        check = api["routes"]
        self.assertEqual(check(records, commits, layers, "home")["home_direct"]["frames"], 1)
        for mode in ("bars", "cached"):
            with self.assertRaises(ValueError):
                check(records, commits, layers, mode)
        with self.assertRaises(ValueError):
            check(records, commits[::-1], layers, "home")
        with self.assertRaises(ValueError):
            check(records, commits[:-1], layers, "home")
        for field in range(len(layers[4][0])):
            bad = list(layers[4][0])
            bad[field] += 1
            with self.assertRaises(ValueError):
                check(records, commits, {**layers, 4: [tuple(bad)] + layers[4][1:]}, "home")
        wall = (b"AB24", 2400, 0, 2)
        app = (b"AB24", 2048, 0, 2)
        for taskbar, suffix in (((b"AB24", 234, 1814, 2), "compact"), (bar, "expanded")):
            candidates = [(app, status, taskbar), (main, status, app, taskbar),
                          (main, app, status, taskbar)]
            for layout, prefix in zip(candidates, ("premult_", "above_status_", "below_status_")):
                stack = profile(layout)
                self.assertEqual(api["screen_layout"](stack), prefix + suffix)
                for index in (0, 9):
                    broken = list(stack[-1])
                    broken[index] += 1
                    self.assertEqual(api["screen_layout"](stack[:-1]+[tuple(broken)]), "other")
        images = {**layers, 5: profile([app, status, bar]), 6: profile([wall, app, status]),
                  7: profile([wall, app, app, status, bar]), 8: profile([main, app, status, bar])}
        timeline = [[i*2, 0x31544b56, *(i*10000000+j for j in range(5))] for i in images]
        history = {i: (t-4000000, t-2, 0, t-1, t+1, t+5)
                   for i, (_, _, t, *_) in enumerate(timeline, 1)}
        stats = check(history, timeline, images, "transitions")
        for key in ("premult_expanded", "wallpaper_status", "wallpaper_overlay", "below_status_expanded"):
            self.assertEqual(stats[key+"_direct"]["frames"], 1)
        with self.assertRaises(ValueError):
            check(history, timeline, images, "home")
        with self.assertRaisesRegex(ValueError, "No full-panel"):
            check(history, timeline, {**images, 8: images[5]}, "transitions")

        images[9] = profile([wall, app, status, (b"AB24", 234, 1814, 2)])
        for i, y in enumerate((48, 79, 804, 2047), 10):
            images[i] = profile([wall, app, (b"AB24", 2000, y, 2), status, bar])
        timeline = [[i*2, 0x31544b56, *(i*10000000+j for j in range(5))] for i in images]
        history = {i: (t-4000000, t-2, 0, t-1, t+1, t+5)
                   for i, (_, _, t, *_) in enumerate(timeline, 1)}
        stats = check(history, timeline, images, "keyboard")
        self.assertEqual(stats["keyboard_direct"]["frames"], 1)
        self.assertEqual(stats["keyboard_slide_direct"]["frames"], 3)
        self.assertEqual(stats["home_compact_direct"]["frames"], 1)
        with self.assertRaisesRegex(ValueError, "Unexpected direct"):
            check(history, timeline, images, "transitions")
        probe = {**images, 12: profile([main, status, (b"AB24", 234, 1780, 2)]),
                 13: profile([wall, app, status, (b"AB24", 268, 1796, 2)])}
        stats = check(history, timeline, probe, "probe690")
        self.assertEqual(stats["raised_opaque_direct"]["frames"], 1)
        self.assertEqual(stats["home_clipped_direct"]["frames"], 1)
        with self.assertRaisesRegex(ValueError, "Unexpected direct"):
            check(history, timeline, probe, "keyboard")
        for i in (12, 13):
            broken = list(probe[i][-1])
            broken[9] += 1
            with self.assertRaisesRegex(ValueError, "Unexpected direct"):
                check(history, timeline, {**probe, i: probe[i][:-1]+[tuple(broken)]}, "probe690")
        for field, value in ((0, 3), (3, 1999), (5, 6152), (6, 1), (9, 47), (9, 2048), (11, 2047)):
            malformed = images[11].copy()
            ime = list(malformed[2])
            ime[field] = value
            malformed[2] = tuple(ime)
            self.assertEqual(api["screen_layout"](malformed), "other")
        records[4] = (*records[4][:2], 39999998, *records[4][3:])
        self.assertEqual(check(records, commits, layers, "bars")["home_client"]["frames"], 1)
        with self.assertRaises(ValueError):
            check(records, commits, layers, "home")

    def test_composer_matching_requires_one_present_per_commit(self):
        api = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))
        records = [api["ENTRY"].pack(api["MAGIC"], i, t-18, t-17, t-3, t-1, t+1, t+2)
                   for i, t in enumerate((1000000, 2000000, 3000000), 1)]
        raw = b"".join(reversed(records))
        found = api["entries"](raw)
        rows = [[i*2, 0x31544b56, *(i*1000000+j for j in range(5))] for i in range(1, 4)]
        window = self.audit["commit_profile"](rows, [(1., 2), (1.1, 6)], [1000002, 3000002], 0, 1)
        match = api["match_swipe"]
        self.assertEqual(match(found, rows, window)["median_ms"]["interval"], 1)
        for bad in (raw[1:], raw[:30], raw + records[1]):
            with self.assertRaises(ValueError):
                api["entries"](bad)
        for bad in ({1: found[1], 3: found[3]}, {**found, 9: found[2]},
                    {**found, 2: (0, *found[2][1:])}, {**found, 2: (*found[2][:2], 0, *found[2][3:])}):
            with self.assertRaises(ValueError):
                match(bad, rows, window)
        for bad in (rows + rows[:1], rows[1:], rows[::2]):
            with self.assertRaises(ValueError):
                match(found, bad, window)

    def test_replay_matches_six_distinct_direct_swipe_windows(self):
        api = runpy.run_path(str(Path(__file__).with_name("replay-h4-spacing.py")))
        replay = api["swipes"]
        data = dict(quick_contacts=True, scroll_pairs=3, frames=[], guest_ns=[])
        commits, rows, frames = [], {}, []
        layers = [[z, 0x30002, 1536, h, 875708993 if z else 875709016, 6144, 2 if z else 1,
                   25, 0, y, 1536, y+h] for z, h, y in ((0, 2048, 0), (1, 48, 0), (2, 234, 1814))]
        for i in range(1, 19):
            t = i*16666667
            data["frames"].append([i/60, 2*i])
            data["guest_ns"].append(t+2)
            commits.append([2*i, 0x31544b56, *(t+j for j in range(5))])
            frames.append([2*i, i, t-7000000, t-5000000, 0, t-2000000, t+1, t+4, "compact", layers])
        for i, k in enumerate(api["KEYS"]):
            window = self.audit["commit_profile"](commits, data["frames"], data["guest_ns"], 3*i, 3*i+2)
            rows[k] = dict(drm=window, missed_captures=0, black_frames=0, changes=3)
        result = replay(data, commits, rows, frames)
        self.assertEqual(sum(r["refresh_gaps"]["intervals"] for r in result.values()), 12)
        for item in result.values():
            self.assertEqual(item["median_ms"]["start_to_present"], 5.)
            self.assertEqual(item["median_ms"]["start_to_flip"], 7.)
            self.assertEqual(item["median_ms"]["present_to_submit"], 2.)
        for malformed in (frames[:-1], frames+frames[:1], [[2, *frames[1][1:]], *frames[1:]]):
            with self.assertRaises(ValueError):
                replay(data, commits, rows, malformed)
        for modified in (dict(missed_captures=1), dict(drm=rows["down"]["drm"]), dict(black_frames=1)):
            with self.assertRaises(ValueError):
                replay(data, commits, dict(rows, up=dict(rows["up"], **modified)), frames)

    def test_spacing_matches_requested_and_actual_gaps_to_validation(self):
        spacing = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))["frame_spacing"]
        m = 1000000
        frames = [(2, 20*m, 20*m), (4, 53*m, 54*m), (6, 70*m, 87*m)]
        spans = [(2, 7*m, 12*m, 13*m), (4, 40*m, 44*m, 45*m), (6, 57*m, 76*m, 77*m)]
        result = spacing(frames, spans)
        self.assertEqual(result["median_margin_ms"], 7)
        self.assertEqual(result["submissions_past_target"], 1)
        self.assertEqual(result["gaps"], [
            dict(seq=4, target_ms=33, validation_ms=33, flip_ms=34, draw_ms=4, margin_ms=8,
                 validation_over_25ms=True),
            dict(seq=6, target_ms=17, validation_ms=17, flip_ms=33, draw_ms=19, margin_ms=-7,
                 validation_over_25ms=False)])
        for ns in (0, 1):
            boundary = [spans[0], (4, 32*m+ns, 44*m, 45*m)]
            item = spacing(frames[:2], boundary)["gaps"][0]
            self.assertEqual(item["validation_ms"], 25)
            self.assertEqual(item["validation_over_25ms"], bool(ns))
        self.assertIsNone(spacing([(2, 0, 13*m)], []))
        for bad in (spans[:2], spans[::-1], spans[:2]+[(6, 39*m, 44*m, 45*m)],
                    spans[:2]+[(6, 57*m, 76*m, 88*m)]):
            with self.assertRaises(ValueError):
                spacing(frames, bad)

    def test_overlapping_renderer_calls_are_counted_once(self):
        api = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))
        commits, records, calls = [], {}, []
        for i in range(1, 4):
            t = i*50000000
            commits.append([2*i, 0x31544b56, *(t+j for j in range(5))])
            records[i] = (t-35000000, t-34000000, t-100000, t-50000, t+100, 0)
            base = t//1000
            for start, end, label in [(33000, 500, "fence"), (32000, 1000, "execute"), (30000, 1500, "sync")]:
                calls.append((base-start, base-end, 36, label))
        window = self.audit["commit_profile"](commits, [(1., 2), (1.1, 6)], [50000002, 150000002], 0, 1)
        match = api["match_swipe"]
        result = match(records, commits, window, calls)["median_ms"]
        self.assertEqual(result["all_calls_union"], 32.5)
        self.assertEqual(result["sync"], 28.5)
        self.assertEqual(result["sync_thread_cpu"], 0.036)
        for bad in (calls[1:], calls + calls[:1], []):
            with self.assertRaises(ValueError):
                match(records, commits, window, bad)

    def test_direct_path_needs_all_three_matching_layers_and_no_target(self):
        api = runpy.run_path(str(Path(__file__).with_name("audit-h4-composer.py")))
        commits = [[2*i, 0x31544b56, *(i*1000000+j for j in range(5))] for i in range(1, 4)]
        window = self.audit["commit_profile"](commits, [(1., 2), (1.1, 6)], [1000002, 3000002], 0, 1)
        records = {i: (t-19, t-10, 0, t-2, t+1, 0) for i, t in enumerate((1000000, 2000000, 3000000), 1)}
        data = bytearray()
        for seq in records:
            for z, (height, y) in enumerate(((2048, 0), (48, 0), (234, 1814))):
                data += struct.pack("<8sQ4I4s3I4i", b"H4LAYER1", seq, z, 0x30002, 1536, height,
                                    b"AB24" if z else b"XB24", 6144, 2 if z else 1, 25, 0, y, 1536, y+height)
        match = api["match_swipe"]
        layers = api["layouts"]
        self.assertEqual(match(records, commits, window, layers=layers(data))["commits"], 3)
        for raw in (data[1:], data[:-64], data+data[:64], data.replace(b"XB24", b"AB24")):
            with self.assertRaises(ValueError):
                match(records, commits, window, layers=layers(raw))
        records[1] = (999981, 999990, 999997, 999998, 1000001, 0)
        with self.assertRaises(ValueError):
            match(records, commits, window, layers=layers(data))

    def test_scheduler_overlap(self):
        profile = self.audit["commit_profile"]
        rows = [[k, 0x31544b56, k*100, k*100+1, k*100+2, k*100+3, k*100+4]
                for k in (2, 4, 6)]
        args = (rows, [(1., 2), (1.1, 6)], [202, 602], 0, 1)
        events = [[k, 0, int(k == 4), 0x31574b56, 0] for k in (2, 4, 6)]
        result = profile(*args, events)["scheduler"]
        self.assertEqual(result["missed_interrupted"], [4])
        self.assertEqual(result["involuntary"], 1)
        self.assertEqual(result["missed_uninterrupted"], [])
        for bad in ([], events[1:], events + events[:1], [None], [events[0][:-1]]):
            with self.assertRaises(ValueError):
                profile(*args, bad)
        for column, value in ((0, 3), (1, -1), (2, True), (3, 1), (4, 2**64)):
            altered = [row.copy() for row in events]
            altered[0][column] = value
            with self.assertRaises(ValueError):
                profile(*args, altered)

    def test_files_must_return_to_the_full_downloads_view(self):
        check = self.audit["settled_files"]
        stable = [(1., False), (2., True)]
        transient = stable + [(3., False), (3.4, False), (4.4, True)]
        self.assertEqual(check(stable, 5.)["interruptions"], 0)
        self.assertEqual(check(transient, 5.), dict(interruptions=1,
                         longest_interruption_ms=1400., stable_before_exit_ms=600.))
        for bad in ([], [(1., False)], transient[:-1], transient + [(4.6, False)],
                    transient + [(4.6, False), (4.9, True)]):
            with self.assertRaises(ValueError):
                check(bad, 5.)

    def test_dense_swipe_timeline(self):
        self.assertEqual(render["FPS"], 60)
        rows = []
        for k, (name, x, y, end, hold, _) in enumerate(self.audit["tour"], 1):
            count = {"Apps": 12, "Scroll down": 61, "Scroll up": 58}.get(name, 0)
            if count:
                self.assertEqual(self.audit["recorder"]["moves"](y, end, hold), count)
            path = [(k + hold*i/(count+1), x, round(y+(end-y)*i/max(count, 1))) for i in range(count+1)]
            rows.append((name, path, k + hold))
        data = dict(duration=10, frames=[[0., 2], [9.9, 4]], events=rows)
        self.assertEqual(self.audit["timings"](data), list(range(11)))
        stock = dict(data, events=[rows[0], ("Settings", [(2., 168, 168)], 2.07), *rows[2:]])
        self.assertEqual(self.audit["timings"](stock, stock_drawer=True), list(range(11)))
        retry = ("Retry apps", [(t+.5, x, y) for t, x, y in rows[0][1]], rows[0][2]+.5)
        delayed = [rows[0], retry, *stock["events"][1:]]
        self.assertEqual(self.audit["timings"](dict(stock, events=delayed), stock_drawer=True),
                         [0, 1, 1.5, *range(2, 11)])
        self.assertEqual(render["timeline"](delayed, 10)[1][2], "Retry app drawer swipe")
        with_tip = [*delayed[:3], ("Done", [(2.5, 261, 448)], 2.57), *delayed[3:]]
        self.assertEqual(self.audit["timings"](dict(stock, events=with_tip), stock_drawer=True),
                         [0, 1, 1.5, 2, 2.5, *range(3, 11)])
        self.assertEqual(render["timeline"](with_tip, 10)[1][4], "Dismiss the taskbar tip")
        for invalid in (dict(stock, incomplete=True), dict(stock, events=[*delayed[:2], retry, *delayed[2:]])):
            with self.assertRaises(ValueError):
                self.audit["timings"](invalid, stock_drawer=True)
        self.assertEqual(self.audit["timings"](data, stock_drawer=True, settings_x=118), list(range(11)))
        for col in (119, 169, None):
            with self.assertRaises(ValueError):
                self.audit["timings"](data, stock_drawer=True, settings_x=col)
        with self.assertRaises(ValueError):
            self.audit["timings"](stock, stock_drawer=True, settings_x=118)
        with self.assertRaises(ValueError):
            self.audit["timings"](data, stock_drawer=True)
        with self.assertRaises(ValueError):
            self.audit["timings"](stock)
        with self.assertRaises(ValueError):
            self.audit["recorder"]["stock_settings_x"](bytes(self.audit["size"]))
        route = self.audit["recorder"]["scroll_route"]
        self.assertEqual(route(1), self.audit["tour"])
        self.assertEqual(route(3)[2:8], self.audit["tour"][2:4] * 3)
        for invalid in (True, 2, "3", 4):
            with self.assertRaises(ValueError):
                route(invalid)
        expanded = rows[:2] + rows[2:4] * 3 + rows[4:]
        repeated = [(label, [(k+(t % 1), x, y) for t, x, y in points], k+(up % 1))
                    for k, (label, points, up) in enumerate(expanded, 1)]
        long_data = dict(duration=14, frames=[[0., 2], [13.9, 4]], events=repeated)
        self.assertEqual(self.audit["timings"](dict(long_data, scroll_pairs=3)), list(range(15)))
        with self.assertRaises(ValueError):
            self.audit["timings"](long_data)
        comparison = runpy.run_path(str(Path(__file__).with_name("render-h4-comparison.py")))
        self.assertEqual(comparison["compare"](data, dict(data, duration=10.03)), 10.03)
        with self.assertRaisesRegex(ValueError, "50 ms"):
            comparison["compare"](data, dict(data, duration=10.1))
        self.assertIn("Inline OpenGL", comparison["labels"](rows, 10))
        steps = [*rows[:2], ("Done", [(2.5, 261, 448)], 2.57), *rows[2:]]
        self.assertEqual(self.audit["timings"](dict(data, events=steps)),
                         [0., 1, 2, 2.5, *range(3, 11)])
        steps[2] = ("Done", [(2.5, 230, 448)], 2.57)
        with self.assertRaises(ValueError):
            self.audit["timings"](dict(data, events=steps))
        self.assertFalse(self.audit["recorder"]["taskbar_tip"](bytes(384 * 512 * 3)))
        self.assertFalse(self.audit["recorder"]["taskbar_tip"](b""))
        rows[2][1].pop(4)
        with self.assertRaises(ValueError):
            self.audit["timings"](data)

    def test_gesture_geometry_and_order(self):
        rows = []
        for k, (name, x, y, end, _, _) in enumerate(self.audit["tour"], 1):
            path = [(k + i/50, x, round(y + (end-y)*i/12)) for i in range(1 if y == end else 13)]
            rows.append((name, path, k + .5))
        data = dict(duration=10, frames=[[0., 2], [9.9, 4]], events=rows)
        self.assertEqual(self.audit["timings"](data), list(range(11)))
        for bad in (dict(data, events=rows[:-1]), dict(data, events=rows[::-1]),
                    dict(data, frames=[[0., 4], [2., 2]]), dict(data, duration=8)):
            with self.assertRaises(ValueError):
                self.audit["timings"](bad)
        rows[2][1][5] = (3.1, 182, 400)
        with self.assertRaises(ValueError):
            self.audit["timings"](data)

    def test_buffered_frames_preserve_source_and_fail_before_index(self):
        save = runpy.run_path(str(Path(__file__).with_name("record-h4-tour.py")))["save_capture"]
        data = dict(duration=1, frames=[[0.0, 2], [0.75, 8]], events=[])
        pixels = [bytes(384 * 512 * 3), b"rgb" * (384 * 512)]
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            save(root, data, pixels)
            self.assertEqual((root / "8.rgb").read_bytes(), pixels[1])
            self.assertEqual(json.loads((root / "tour.json").read_text()), data)
            self.assertFalse((root / "4.rgb").exists())
            with self.assertRaises(FileExistsError):
                save(root, data, pixels)
        for invalid in (pixels[:1], [pixels[0], b"short"]):
            with tempfile.TemporaryDirectory() as d:
                with self.assertRaises(ValueError):
                    save(Path(d), data, invalid)
                self.assertFalse((Path(d) / "tour.json").exists())

    def test_clock_grid_detection(self):
        measure = runpy.run_path(str(Path(__file__).with_name("measure-vm-tap.py")))
        grid = bytes(428 * 96)
        blue = b"\x23" * len(grid)
        self.assertEqual(measure["dark_grid_count"]([(1, blue), (2, grid), (3, blue)]), 1)
        with self.assertRaises(ValueError):
            measure["dark_grid_count"]([(1, grid[:-1])])

    def test_direct_clock_evidence(self):
        read = runpy.run_path(str(Path(__file__).with_name("report-h4-apps.py")))["clock_evidence"]
        stage = "VM DeskClock main activity software Canvas verified\n"
        tap = ('VM shortcut tapClock {"clock_dark_grids": 0, "clock_updates": 12, '
               '"frames": 7, "match_ms": 1250}\n')
        self.assertEqual(read(stage + tap)["updates"], 12)
        self.assertIsNone(read('VM shortcut tapClock {"frames": 7}'))
        for bad in (stage, tap, stage + tap * 2, stage + tap.replace(": 0", ": 1"),
                    stage + tap.replace("12,", "5,"), stage + tap.replace(": 0", ": false")):
            with self.assertRaises(ValueError):
                read(bad)

    def test_tour_times_dark_interval_and_rejects_missing_clock(self):
        import json
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        events = []
        for k, (name, x, y, end, _, _) in enumerate(self.audit["tour"], 1):
            pts = [(k+i/50, x, round(y+(end-y)*i/12)) for i in range(1 if y == end else 13)]
            events.append((name, pts, k+.5))
        screens = [(0, 20), (1.3, 21), (2.4, 22), (3.1, 23), (3.3, 24), (3.4, 25),
                   (4.1, 24), (4.3, 23), (4.5, 22), (5.3, 20), (6.4, 26), (7.2, 20),
                   (8.1, 0), (8.2, 0), (8.6, 27), (9.3, 20)]
        def color(value):
            return lambda fmt, buf: buf[0] == value
        checks = dict(vk=dict(launcher_sample=color(20)), drawer=color(21), settings_uncovered=color(22),
                      downloads=color(26), clock=color(27))
        with TemporaryDirectory() as tmp, patch.dict(self.audit["checks"], checks):
            root = Path(tmp)
            frames = []
            for i, (t, channel) in enumerate(screens, 1):
                (root / f"{2*i}.rgb").write_bytes(bytes([channel]) * self.audit["size"])
                frames.append([t, 2*i])
            (root / "tour.json").write_text(json.dumps(dict(events=events, frames=frames, duration=10)))
            report = self.audit["audit"](root)
            self.assertEqual(report["down"]["first_change_ms"], 100.)
            self.assertEqual(report["down"]["changes"], 3)
            self.assertEqual(report["down"]["longest_change_gap_ms"], 200.)
            self.assertEqual(report["down"]["motion_span_ms"], 300.)
            self.assertNotIn("guest_motion_ms", report["down"])
            data = json.loads((root / "tour.json").read_text())
            stamps = [round((t + 100) * 1e9) for t, _ in frames]
            for invalid in (stamps[:-1], stamps[::-1], [1] * len(stamps), None):
                with self.assertRaisesRegex(ValueError, "guest commit"):
                    self.audit["timings"](dict(data, guest_ns=invalid))
            data["guest_ns"] = stamps
            (root / "tour.json").write_text(json.dumps(data))
            down = self.audit["audit"](root)["down"]
            self.assertEqual(down["guest_changes_per_s"], 6.67)
            self.assertEqual(down["max_gap_without_capture_loss_ms"], 200.)
            self.assertEqual(down["missed_captures"], 0)
            # Drop a sequence number between the first and second changes.
            for i in reversed(range(4, len(frames))):
                seq = data["frames"][i][1]
                (root / f"{seq}.rgb").rename(root / f"{seq+2}.rgb")
                data["frames"][i][1] += 2
            (root / "tour.json").write_text(json.dumps(data))
            down = self.audit["audit"](root)["down"]
            self.assertEqual(down["missed_captures"], 1)
            self.assertEqual(down["max_gap_without_capture_loss_ms"], 100.)
            self.assertEqual(report["clock"], dict(first_ms=600., black_ms=500., black_frames=2))
            (root / "32.rgb").write_bytes(bytes(self.audit["size"]))
            with self.assertRaisesRegex(ValueError, "final screen for clock"):
                self.audit["audit"](root)

    def test_unrecognized_manifest_rejected(self):
        clock = runpy.run_path(str(Path(__file__).with_name("h4-clock-canvas.py")))
        with self.assertRaises((RuntimeError, ValueError)):
            clock["manifest"](bytes(19104))


if __name__ == "__main__":
    unittest.main()
