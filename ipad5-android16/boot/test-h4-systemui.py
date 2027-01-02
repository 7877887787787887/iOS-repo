"""Synthetic logd and path checks for the independent H4 SystemUI probe."""
from pathlib import Path
import runpy
import struct
import unittest

probe = runpy.run_path(str(Path(__file__).with_name("check-h4-systemui.py")))
header = probe["entries"].__globals__["HEADER"]


def record(tag, text, seq, pid=65, uid=1000):
    data = b"\x04" + tag + b"\0" + text + b"\0"
    return header.pack(uid, pid, pid, seq, 0, 0, len(data)) + data


class FrameTiming(unittest.TestCase):
    audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-frames.py")))
    identity = (65, 20, 171, 32, 500)

    def frame(self, seq, times, pid=171):
        fields = zip(self.audit["phases"], times, strict=True)
        body = "Davey! " + ", ".join(f"{k}={v * 1000000}" for k, v in fields)
        return (10042, pid, seq, 4, body.encode())

    def test_window_durations_are_separate_from_the_swap_interval(self):
        row = self.frame(51, (5, 6, 7, 10, 11, 12, 13, 15, 4512, 4513))
        raw = b", DequeueBufferDuration=9685, QueueBufferDuration=2968537, "
        report = self.audit["analyze"](self.identity, [(*row[:4], row[4] + raw)])
        frame = report["retained_frames"][0]
        self.assertEqual(frame["last_window_ms"], {"dequeue": 0.01, "queue": 2.969})
        self.assertEqual(report["swap_ms"], 4497)
        parse = self.audit["last_window_times"]
        self.assertEqual(parse(raw.replace(b"9685", b"0"))["dequeue"], 0)
        for bad in (b"", raw + raw, raw.split(b", Queue")[0], raw.replace(b"9685", b"-1"),
                    raw.replace(b"9685", b"9223372036854775808"), raw.replace(b"9685", b"9ms")):
            self.assertIsNone(parse(b"Davey! ..." + bad))

    def test_simultaneous_swap_and_traversal_count_once(self):
        first = self.frame(40, (5, 6, 7, 10, 11, 12, 13, 15, 22, 23))
        second = self.frame(41, (12, 13, 14, 20, 21, 22, 23, 24, 25, 26))
        other = self.frame(42, range(100, 110), pid=172)
        old = self.frame(10, range(100, 110))
        report = self.audit["analyze"](self.identity, [old, first, first, other, second])
        self.assertEqual(len(report["retained_frames"]), 2)
        self.assertEqual(report["covered_ms"], 21)
        self.assertEqual(report["swap_ms"], 8)
        self.assertEqual(report["traversal_ms"], 9)
        self.assertEqual(report["concurrent_swap_traversal_ms"], 5)

    def test_incomplete_and_conflicting_frames(self):
        ok = self.frame(40, range(1, 11))
        bad = self.frame(41, range(20, 10, -1))
        short = (10042, 171, 42, 4, b"Davey! duration=500ms")
        analyze = self.audit["analyze"]
        self.assertEqual(analyze(self.identity, [ok, bad, short])["incomplete"], 2)
        with self.assertRaises(ValueError):
            analyze(self.identity, [bad, short])
        with self.assertRaises(ValueError):
            analyze(self.identity, [ok, self.frame(40, range(2, 12))])


    driver = runpy.run_path(str(Path(__file__).with_name("audit-h4-ui-driver.py")))

    def test_driver_calls_clip_and_count_nested_work_once(self):
        frames = [self.frame(80, (1, 2, 3, 4, 5, 6, 7, 10, 55, 60)),
                  self.frame(121, range(40000, 41000, 100))]
        spans = [(10042, 171, 40+i, 4, text) for i, text in enumerate((
            b"draw 1000 50000 3000", b"jit 15000 40000 4000", b"opt 16000 33000 2000",
            b"jit 30000 46000 4000", b"setup 45000 56000 1000", b"draw 60000 77000 100",
            b"jit 60000"))]
        result = self.driver["analyze"](self.identity, frames, spans + spans)
        self.assertEqual(result["frame_seq"], 80)
        self.assertEqual(result["compiler_us"], 31000)
        self.assertEqual(result["observed_us"], 45000)
        self.assertEqual(result["damaged_records"], 1)
        self.assertEqual(result["calls"]["jit"]["contained_thread_cpu_us"], 8000)
        self.assertEqual(result["calls"]["setup"]["contained_thread_cpu_us"], 0)
        validate = self.driver["validate"]
        self.assertEqual(validate(result), result)
        for changes in (dict(swap_us=1), dict(start_us=0), dict(observed_us=2000),
                        dict(compiler_us=50000), dict(calls={}), dict(frame_seq=True),
                        dict(damaged_records=-1), dict(last_window_ms={"queue": 0.2}),
                        dict(last_window_ms={"queue": float("nan"), "dequeue": 0.5})):
            with self.assertRaises(ValueError):
                validate(dict(result, **changes))
        import json
        options = runpy.run_path(str(Path(__file__).with_name("report-h4-apps.py")))["vm_options"]
        labels = ["VM SystemUI spans required", "VM SystemUI driver calls " + json.dumps(result),
                  "VM SystemUI spans verified"]
        self.assertEqual(options("\n".join(labels))["systemui_driver_calls"], result)
        for bad in (labels[::-1], labels[1:], labels[:2], labels[::2], labels * 2,
                    labels + ["VM SystemUI codegen verified"]):
            with self.assertRaises(ValueError):
                options("\n".join(bad))

    def test_driver_timing_requires_one_ui_writer_and_valid_intervals(self):
        frame = self.frame(80, (1, 2, 3, 4, 5, 6, 7, 10, 55, 60))
        ok = (10042, 171, 40, 4, b"jit 14000 37000 1000")
        for bad in ((10000, *ok[1:]), (10042, 172, *ok[2:]), (10042, 171, 19, 4, ok[4]),
                    (*ok[:3], 3, ok[4]), (*ok[:4], b"draw 13000 25000 7000"),
                    (10042, 171, 41, 4, b"jit 15000 42000 40000"),
                    (10042, 171, 41, 4, b"jit 42000 15000 3000")):
            with self.assertRaises(ValueError):
                self.driver["analyze"](self.identity, [frame], [ok, bad])
        for data in ([], [(*ok[:4], b"jit 60000 80000 3000")], [(*ok[:4], b"jit 60000")]):
            with self.assertRaises(ValueError):
                self.driver["analyze"](self.identity, [frame], data)


    sched = runpy.run_path(str(Path(__file__).with_name("audit-h4-ui-scheduler.py")))

    def scheduler_report(self, driver, samples):
        frame = self.frame(80, (1, 2, 3, 4, 5, 6, 7, 10, 55, 60))
        return self.sched["analyze"](self.identity, [frame], driver, samples)

    compiler = (10042, 171, 40, 4, b"jit 14000 37000 1000")
    counters = (10042, 171, 39, 4, b"jit 14000 37000 21900 7 100 -4 -4")

    def test_wait_and_cpu_use_same_compiler_interval(self):
        rows = [self.compiler, (10042, 171, 50, 4, b"opt 37000 49000 9000")]
        samples = [self.counters, (10042, 171, 49, 4, b"opt 37000 49000 2500 5 75 99 0")]
        report = self.scheduler_report(rows * 2, samples[::-1] + samples)
        self.assertEqual(report["totals_us"], dict(elapsed=35000, cpu=10000, runnable_wait=24400, bracket=175))
        self.assertEqual(report["calls"][1]["nice"], [None, 0])
        self.assertEqual(report["calls"][0]["slices"], 7)

    def test_partial_lost_and_unavailable_samples_are_not_zero_wait(self):
        rows = [self.compiler, (10042, 171, 55, 4, b"opt 2000 11000 8000"),
                (10042, 171, 53, 4, b"jit 12000 24000 2000"),
                (10042, 171, 51, 4, b"opt 38000 48000 7000"),
                (10042, 171, 49, 4, b"jit 41000 54000 8000")]
        samples = [self.counters, (10042, 171, 52, 4, b"jit 12000"),
                   (10042, 171, 50, 4, b"opt 38000 48000 -1 -1 20 -4 -4"),
                   (10042, 171, 48, 4, b"jit 41000 54000 4000 6 1200 0 0")]
        report = self.scheduler_report(rows, samples)
        self.assertEqual(report["omitted"], dict(partial=1, missing=1, unavailable=1, imprecise=1))
        self.assertEqual(report["damaged"], 1)
        self.assertEqual(report["totals_us"]["elapsed"], 23000)
        with self.assertRaises(ValueError):
            self.scheduler_report(rows, samples[1:])

    def test_overlap_has_no_combined_wait_time(self):
        report = self.scheduler_report([self.compiler, (10042, 171, 50, 4, b"opt 30000 46000 3000")],
                                       [self.counters, (10042, 171, 49, 4, b"opt 30000 46000 7000 3 80 0 0")])
        self.assertFalse(report["disjoint"])
        self.assertNotIn("totals_us", report)

    def test_wrong_scheduler_writer_clock_sequence_or_counter(self):
        ok = self.counters
        for bad in ((10043, *ok[1:]), (10042, 172, *ok[2:]), (*ok[:2], 20, *ok[3:]),
                    (*ok[:2], 40, *ok[3:]), (*ok[:2], 41, *ok[3:]), (*ok[:3], 6, ok[4]),
                    *((*ok[:4], ok[4].replace(old, new)) for old, new in (
                       (b"jit", b"opt"), (b"37000", b"37001"), (b"21900", b"25000"),
                       (b"21900", b"-1"), (b"-4", b"20"), (b"100 -4", b"1100 -4")))):
            with self.assertRaises(ValueError):
                self.scheduler_report([self.compiler], [bad])
        with self.assertRaises(ValueError):
            self.scheduler_report([self.compiler], [ok, (*ok[:2], 38, *ok[3:])])


class UiDiagnostic(unittest.TestCase):
    def test_sampler_hash_matches_the_guest_builder(self):
        import hashlib
        here = Path(__file__).parent
        body = (here / "sample-h4-ui.sh").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual((here / "staged-software-display.py").read_text().count(
            hashlib.sha256(body).hexdigest()), 1)

    diagnostic = runpy.run_path(str(Path(__file__).with_name("audit-h4-ui.py")))

    @staticmethod
    def rows(lines):
        return [(2000, 321, i, 4, line.encode()) for i, line in enumerate(lines, 1)]

    def test_swap_window_excludes_partial_scans_and_dropped_records(self):
        cpu = self.rows([f"cpu 123 {i} {i}.00 {i}.04" + " 1 1.500 2.500" * 6
                         for i in (1, 2, 3, 4, 6, 7, 8)])
        spans = self.rows(["span 123 render swap 1.500000 8.020000", "end 123 1 1"])
        analyze = self.diagnostic["analyze"]
        report = analyze(123, cpu, spans)
        self.assertEqual(report["intervals"], [3, 4, 7])
        self.assertEqual(report["groups"]["render"]["runnable_wait_ms"], 7.5)
        self.assertEqual(report["groups"]["main"]["cpu_ms"], 4.5)
        self.assertEqual(report["sample_elapsed_ms"], 3000)
        for invalid in (spans[:-1], spans[::-1][:1], spans + [(2000, 322, 6, 4, b"end 123 1 1")]):
            with self.assertRaises(ValueError):
                analyze(123, cpu, invalid)
        for invalid in (cpu[:1], [(1000, 321, 1, 4, b"bad")], [cpu[1], cpu[3]]):
            with self.assertRaises(ValueError):
                analyze(123, invalid, spans)
        with self.assertRaises(ValueError):
            analyze(122, cpu, spans)

    def test_geometry_requires_both_local_routine_types(self):
        check = probe["geometry"]
        identity = (65, 20, 171, 32, 500)
        vertex = (10042, 171, 22, 4, b"vertex")
        setup = (10042, 171, 23, 4, b"setup")
        check(identity, [setup, vertex, vertex])
        for rows in ([setup], [vertex, (*setup[:4], b"pixel")], [vertex, (10043, *setup[1:])],
                     [vertex, (10042, 170, *setup[2:])], [vertex, (*vertex[:4], b"setup")],
                     [vertex, (*setup[:2], 19, *setup[3:])], [vertex, setup, (*setup[:2], 30, *setup[3:])]):
            with self.assertRaises(ValueError):
                check(identity, rows)

    def test_timing_header_and_compatibility_guards(self):
        import hashlib
        here = Path(__file__).parent
        header = (here / "h4-systemui-time.inc").read_bytes().replace(b"\\r\\n", b"\\n")
        self.assertIn(b"CLOCK_MONOTONIC", header)
        self.assertNotIn(b"CLOCK_BOOTTIME", header)
        script = here / "build-h4-swiftshader.py"
        self.assertIn(hashlib.sha256(header).hexdigest(), script.read_text())
        generate = runpy.run_path(str(script))["generate"]
        for opts in (dict(ui_geometry=True, ui_codegen=True), dict(ui_geometry=True, ui_timing=True),
                     dict(ui_geometry=True, small=True), dict(ui_timing=True, timing=True)):
            with self.assertRaises(ValueError):
                generate(None, None, jit=1, swizzle=True, **opts)

    def test_codegen_needs_exact_systemui_process(self):
        identity = (65, 20, 171, 32, 500)
        check = probe["codegen"]
        row = (10042, 171, 22, 4, b"local codegen none")
        check(identity, [row, row])
        for rows in ([], [(10042, 172, *row[2:])], [(1000, *row[1:])],
                     [(*row[:2], 18, *row[3:])], [(*row[:3], 6, row[4])],
                     [row, (*row[:2], 23, *row[3:])], [(*row[:4], b"wrong")]):
            with self.assertRaises(ValueError):
                check(identity, rows)


class SystemUI(unittest.TestCase):
    def split_camera(self, cut, *, kind=b"top-activity", owner=10061, tid=65,
                     sequence=20, extra=b"", tail=True, component=None):
        component = component or b"{com.android.camera2/com.android.camera.CameraLauncher}"
        def string(s):
            return struct.pack("<BI", 2, len(s)) + s
        binary = (struct.pack("<IBBBiBiBi", 30014, 3, 6, 0, 0, 0, 2474, 0, owner) +
                  string(b"com.android.camera2") + string(kind) + string(component))
        evidence = header.pack(1000, 65, tid, sequence, 0, 0, len(binary)) + binary
        text = record(b"ActivityManager", b"Start proc 2474:com.android.camera2/u0a61 for "
                      + kind + b" " + component, 21)
        pos = text.index(b"u0a61") + cut
        data = bytearray(5 * 16384)
        data[:len(evidence)] = evidence
        data[16384-pos:16384] = text[:pos]
        if tail:
            data[32768:32768+len(text)-pos] = text[pos:]
        if extra == b"duplicate":
            data[49152:49152+len(text)-pos] = text[pos:]
        elif extra == b"conflict":
            data[49152:49152+len(evidence)] = header.pack(1000, 65, 65, 17, 0, 0, len(binary)) + binary
        elif extra == b"adjacent":
            data[16384:16384+len(text)-pos] = text[pos:]
        return bytes(data) + record(b"J72Camera", b"no camera devices", 27, 2474, 10061)

    def test_cross_page_camera_requires_real_uid_suffix(self):
        for cut in range(6):
            with self.subTest(cut=cut):
                result = probe["camera_guard"](self.split_camera(cut), 65, 5)
                self.assertEqual((result["uid"], result["pid"], result["start"], result["handled"]),
                                 (10061, 2474, 21, 27))
        adjacent = self.split_camera(2, extra=b"adjacent", tail=False, tid=66)
        self.assertEqual(probe["camera_guard"](adjacent, 65, 5)["uid"], 10061)

    def test_split_camera_rejects_ambiguous_or_unrelated_pages(self):
        for args in (dict(extra=b"duplicate"), dict(extra=b"conflict"), dict(owner=10062),
                     dict(owner=9000), dict(tid=66), dict(sequence=22), dict(tail=False),
                     dict(kind=b"service"), dict(component=b"other")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                probe["camera_guard"](self.split_camera(3, **args), 65, 5)

    def test_camera_identity_survives_eviction_but_conflicts_fail(self):
        start = record(b"ActivityManager", b"Start proc 171:com.android.camera2/u0a9 for activity", 21)
        event = record(b"J72Camera", b"no camera devices", 24, 171, 10009)
        early = probe["camera_sample"](start + event, 65, 5)
        guard = probe["camera_guard"]
        for final in (b"", start, event, start + event):
            got = guard(final, 65, 5, early)
            self.assertEqual((got["uid"], got["pid"], got["start"], got["handled"]),
                             (10009, 171, 21, 24))
        for final in (record(b"ActivityManager", b"Process com.android.camera2 has died", 28),
                      record(b"ActivityManager", b"ANR in com.android.camera2", 27),
                      start.replace(b"171:", b"175:"),
                      record(b"J72Camera", b"no camera devices", 25, 171, 10009)):
            with self.assertRaises(ValueError):
                guard(final, 65, 5, early)

    def test_camera_rejects_cross_sample_join_and_wrong_uid(self):
        start = record(b"ActivityManager", b"Start proc 171:com.android.camera2/u0a9 for activity", 21)
        event = record(b"J72Camera", b"no camera devices", 24, 171, 10009)
        for first, last in ((start, event), (event, start),
                            (start.replace(b"u0a9", b"u0a8") + event, b""),
                            (b"", start.replace(b"u0a9", b"u1a9") + event)):
            with self.assertRaises(ValueError):
                sample = probe["camera_sample"](first, 65, 5)
                probe["camera_guard"](last, 65, 5, sample)

    def test_camera_requires_guard_from_the_launched_process(self):
        check = probe["camera_guard"]
        start = record(b"ActivityManager", b"Start proc 171:com.android.camera2/u0a9 for activity", 21)
        event = record(b"J72Camera", b"no camera devices", 24, 171, 10009)
        check(start + event, 65, 5)
        check(event + start + event, 65, 5)
        for bad in (start, event, start.replace(b"171:", b"172:") + event,
                    start + record(b"J72Camera", b"no camera devices", 20, 171, 10009),
                    start + record(b"J72Camera", b"no camera devices", 24, 171, 1000),
                    start + event + record(b"J72Camera", b"no camera devices", 25, 171, 10009),
                    start + event + record(b"ActivityManager", b"ANR in com.android.camera2", 29)):
            with self.assertRaises(ValueError):
                check(bad, 65, 5)
        for server, after in ((64, 5), (65, 22)):
            with self.assertRaises(ValueError):
                check(start + event, server, after)

    def test_stable_service_identity_after_text_rotation(self):
        name = b"com.android.systemui"
        def field(raw):
            return struct.pack("<BI", 2, len(raw)) + raw

        def event(tag, seq, proc):
            start = tag == 30014
            data = struct.pack("<IBBBiBi", tag, 3, 6 if start else 3, 0, 0, 0, proc)
            if start:
                data += struct.pack("<Bi", 0, 10073)
            data += field(name)
            if start:
                data += field(b"service") + field(b"{com.android.systemui/com.android.systemui.S}")
            return header.pack(1000, 65, 69, seq, 0, 0, len(data)) + data

        first = event(30014, 120, 1071)
        bound = event(30010, 126, 1071)
        text = record(b"ActivityManager", b"Start proc 1071:com.android.systemui/u0a73 for service", 123)
        tail = record(b"ActivityManager", b"other service", 130)
        timing = record(b"SystemUIBootTiming", b"StartServices took to complete: 1120ms", 145, 1071, 10073)
        expected = (65, 120, 1071, 145, 1120)
        for retained in (text + tail, tail):
            self.assertEqual(probe["service_record"](first + bound + retained + timing, stable=True),
                             expected)
        self.assertEqual(probe["service_record"](first + bound + tail + timing), expected)
        for bad in (first + tail, bound + tail, first + event(30010, 126, 1072) + tail,
                    first + bound + event(30014, 151, 1072) + tail,
                    first + bound + text.replace(b"1071:", b"1072:"),
                    first + bound + record(b"ActivityManager", b"other", 118),
                    first + bound + record(b"ActivityManager", name + b" has died", 151)):
            with self.assertRaises(ValueError):
                probe["service_record"](bad + timing, stable=True)

    def test_split_service_total(self):
        page = 16384
        am, timing = b"ActivityManager", b"SystemUIBootTiming"
        start = record(am, b"Start proc 120:com.android.systemui/u0a1 for service", 4)
        def ui(text, seq):
            return record(timing, text, seq, 120, 10001).replace(b"\x04" + timing, b"\x02" + timing)
        prev = ui(b"StartServices com.android.systemui.VendorServices took to complete: 0ms", 9)
        total = ui(b"StartServices took to complete: 924ms", 10)
        after = record(b"ActivityManager", b"status", 24)
        def pages(cut=15, left=prev, right=after, repeat=False):
            pos = header.size + cut
            end = left + total[:pos]
            tail = (total[pos:] + right).ljust(page, b"\0")
            return start.ljust(page - len(end), b"\0") + end + bytes(page) + tail * (2 if repeat else 1)
        for cut in (9, 15, 20, 28, 49, 57):
            self.assertEqual(probe["service_record"](pages(cut)), (65, 4, 120, 10, 924))
        self.assertEqual(probe["split_service"](pages(), 65, 120, 4, 10001), {(10, 924)})
        self.assertFalse(probe["split_service"](pages(), 65, 120, 4, 10002))
        for bad in (pages(8), pages(repeat=True), pages(left=b""), pages(right=b""),
                    pages(left=prev.replace(b"VendorServices", b"?")),
                    pages(right=record(am, b"status", 9)), pages(right=record(am, b"status", 1000)),
                    pages(right=record(am, b"status", 24, 66)), pages(right=record(am, b"status", 24, uid=10001)),
                    pages().replace(b"924ms", b"?24ms")):
            with self.assertRaises(ValueError):
                probe["service_record"](bad)

    def test_bind_process_start_to_service_completion(self):
        am, timing = b"ActivityManager", b"SystemUIBootTiming"
        started = b"Start proc 120:com.android.systemui/u0a1 for service"
        completed = b"StartServices took to complete: 546ms"
        a = record(am, started, 4)
        b = record(timing, completed, 10, 120, 10001)
        self.assertEqual(probe["confirm"](a + b + a + b), 546)
        for bad in (a, b, a + b[:-1], a + record(timing, completed, 3, 120),
                    a + record(timing, completed, 10, 121),
                    a + record(timing, b"Other" + completed, 10, 120),
                    record(am, started, 4, uid=10001) + b,
                    a + b + record(am, b"Process com.android.systemui has died", 14),
                    a + b + record(am, b"ANR in com.android.systemui", 14),
                    a + b + record(am, started, 11)):
            with self.assertRaises(ValueError):
                probe["confirm"](bad)

    def test_focus_needs_the_last_delivered_launcher_channel(self):
        channel = b"88abc com.android.launcher3/com.android.launcher3.uioverrides.QuickstepLauncher"

        def event(seq, action, target=channel, pid=65, uid=1000):
            msg = b"Focus " + action + b" " + target
            body = (probe["FOCUS_PREFIX"] + struct.pack("<I", len(msg)) + msg
                    + struct.pack("<BI", 2, 8) + b"reason=x")
            return header.pack(uid, pid, 86, seq, 0, 42, len(body)) + body
        check = probe["launcher_focused"]
        request, grant = event(2, b"request"), event(3, b"entering")
        self.assertTrue(check(grant + request + grant, 65, 1))
        for invalid in (request, grant, request + grant[:-1], request + grant + event(4, b"leaving"),
                        request + event(3, b"entering", b"b" + channel),
                        request + event(3, b"entering", uid=10123),
                        request + event(3, b"entering", pid=72),
                        request + grant + event(3, b"leaving"),
                        request + grant + event(4, b"entering", b"unrelated"),
                        request + grant.replace(b"\x02\x08\x00", b"\x02\x09\x00")):
            self.assertFalse(check(invalid, 65, 1))
        self.assertFalse(check(request + grant, 65, 2))

    def test_split_request_still_needs_a_matching_grant(self):
        page = 16384
        channel = b"5b46cb9 com.android.launcher3/com.android.launcher3.uioverrides.QuickstepLauncher"

        def event(seq, action, reason):
            msg = b"Focus " + action + b" " + channel
            body = (probe["FOCUS_PREFIX"] + struct.pack("<I", len(msg)) + msg
                    + struct.pack("<BI", 2, len(reason)) + reason)
            return header.pack(1000, 827, 854, seq, 10, 42, len(body)) + body
        request = event(13804, b"request", b"reason=UpdateInputWindows")
        grant = event(14183, b"entering", b"reason=x")
        cut = header.size + 108
        head = bytes(page-cut) + request[:cut] + bytes(page)
        draw = (struct.pack("<IBBBI", 60004, 3, 2, 2, 22) + b"VRI[QuickstepLauncher]"
                + struct.pack("<BI", 2, 39) + b"applyTransactionOnDraw applyImmediately")

        def tail(seq=13808, sec=10):
            return request[cut:] + header.pack(10070, 1405, 1405, seq, sec, 43, len(draw)) + draw
        check = probe["launcher_focused"]
        good = head + tail() + grant
        self.assertTrue(check(good, 827, 9017))
        for bad in (head + tail(), head + tail(13809) + grant, head + tail(sec=12) + grant,
                    good.replace(b"reason=Update", b"reason=Hidden"),
                    good.replace(b"VRI[", b"XXX["), good.replace(b"5b46cb9", b"5b46cc0", 1),
                    good.ljust(3*page, b"\0") + tail()):
            self.assertFalse(check(bad, 827, 9017))

    def test_stopped_focus_prefix_needs_unique_parts_and_channel(self):
        page = 16384
        chan = b"242e226 com.android.launcher3/com.android.launcher3.uioverrides.QuickstepLauncher"
        def event(action, seq, reason):
            msg = b"Focus "+action+b" "+chan
            data = probe["FOCUS_PREFIX"] + struct.pack("<I",len(msg)) + msg
            data += struct.pack("<BI",2,len(reason))+reason
            return header.pack(1000,834,934,seq,18,42,len(data))+data
        req = event(b"request",90,b"reason=UpdateInputWindows")
        grant = event(b"entering",98,b"reason=Window became focusable. Previous reason: NOT_VISIBLE")
        draw = (struct.pack("<IBBBI",60004,3,2,2,12)+b"VRI[Taskbar]"
                +struct.pack("<BI",2,27)+b"reportDrawFinished seqId=13")
        def guest(cut, following=99, ns=43):
            h = header.size+cut
            return (req.ljust(page-h,b"\0")+grant[:h]+bytes(page)
                    +grant[h:]+header.pack(10067,1321,1321,following,18,ns,len(draw))+draw).ljust(3*page,b"\0")
        check = probe["launcher_focused"]
        for cut in (4,5,6):
            good = guest(cut)
            self.assertTrue(check(good,834,0,stopped=True))
            self.assertFalse(check(good,834,0))
        for bad in (guest(6,100),guest(6,ns=41),guest(6,ns=70000000),
                    good.replace(b"242e226",b"1234567",1), good.replace(b"Taskbar",b"Missing"),
                    good+good[:page],good+good[2*page:],good+event(b"leaving",101,b"reason=x")):
            self.assertFalse(check(bad,834,0,stopped=True))

    def test_stopped_split_grant_header_needs_bracketing_activity_events(self):
        page = 16384
        channel = b"c88f8ec com.android.launcher3/com.android.launcher3.uioverrides.QuickstepLauncher"

        def event(seq, action, reason, pid=835):
            msg = b"Focus "+action+b" "+channel
            data = probe["FOCUS_PREFIX"] + struct.pack("<I", len(msg)) + msg
            data += struct.pack("<BI", 2, len(reason)) + reason
            return header.pack(1000, pid, 935, seq, 19, 40_000_000, len(data)) + data

        req = event(16826, b"request", b"reason=UpdateInputWindows")
        def guest(cut=23, pid=835, token=45, ns=65_000_000, last=16871, delta=1):
            before = struct.pack("<IBBBiBiBI", 30048, 3, 3, 0, 0, 0, 45, 2, 32)
            before += b"com.android.deskclock/.DeskClock"
            left = header.pack(1000, 835, 858, 16858, 19, 20_000_000, len(before)) + before
            stop = struct.pack("<IBBBiBI", 30049, 3, 4, 0, token, 2, 31)
            stop += b"com.android.deskclock.DeskClock"
            stop += struct.pack("<BI", 2, 18)+b"STOP_ACTIVITY_ITEM"+struct.pack("<Bq", 1, delta)
            right = header.pack(10057, 1963, 1963, last, 19, ns, len(stop)) + stop
            grant = event(16865, b"entering", b"reason=Window became focusable. Previous reason: NOT_VISIBLE", pid)
            return (req.ljust(page-cut-len(left), b"\0")+left+grant[:cut]
                    +bytes(page)+grant[cut:]+right).ljust(3*page, b"\0")

        check = probe["launcher_focused"]
        for cut in range(20, 29):
            self.assertTrue(check(guest(cut), 835, 0, stopped=True))
            self.assertFalse(check(guest(cut), 835, 0))
        good = guest()
        for bad in (guest(19), guest(29), guest(pid=836), guest(token=44), guest(delta=-1),
                    guest(ns=33_000_000), guest(ns=130_000_000), guest(last=16865),
                    guest(last=17001), good.replace(b"c88f8ec", b"c88f8ea", 1),
                    good.replace(b"STOP_ACTIVITY_ITEM", b"STOP_ACTIVITY_FAIL"),
                    good.replace(b"NOT_VISIBLE", b"NOT_ALLOWED"),
                    good+good[:page], good+good[2*page:], good[:2*page+195],
                    good+event(16879, b"leaving", b"reason=x")):
            self.assertFalse(check(bad, 835, 0, stopped=True))

    def test_split_grant_requires_unique_tail_and_next_log_header(self):
        page = 16384
        channel = b"4449572 com.android.launcher3/com.android.launcher3.uioverrides.QuickstepLauncher"

        def record(seq, action):
            msg = b"Focus " + action + b" " + channel
            body = (probe["FOCUS_PREFIX"] + struct.pack("<I", len(msg)) + msg
                    + struct.pack("<BI", 2, 8) + b"reason=x")
            return header.pack(1000, 65, 86, seq, 12, 42, len(body)) + body

        def split(tail_seq=9, seconds=12, ns=45):
            request = record(4, b"request")
            grant = record(8, b"entering")
            a = header.size + 30
            tail = grant[a:] + header.pack(10073, 82, 84, tail_seq, seconds, ns, 4) + b"next"
            return request.ljust(page - a, b"\0") + grant[:a] + bytes(page) + tail

        check = probe["launcher_focused"]
        good = split()
        self.assertTrue(check(good, 65, 1))
        extra = good.ljust(3 * page, b"\0") + good[2 * page:]
        for bad in (extra, split(10), split(seconds=16), split(ns=11), good[:-1],
                    good[:2 * page], good[:2 * page] + b"x" + good[2 * page + 1:],
                    good[:2 * page] + good[2 * page:].replace(b"reason=x", b"unknown!")):
            self.assertFalse(check(bad, 65, 1))

    def test_reject_unrelated_directory(self):
        for name in ("/dev/shm", "/tmp/j72t-staged-aaaaaaaa", "/dev/shm/j72t-staged-"):
            with self.assertRaises(ValueError):
                probe["inspect"](Path(name))


if __name__ == "__main__":
    unittest.main()
