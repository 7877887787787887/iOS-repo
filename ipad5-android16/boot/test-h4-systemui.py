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
