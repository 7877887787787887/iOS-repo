"""Negative and positive checks for the fixed KVM CPU test."""
from pathlib import Path
import runpy
import tempfile
import unittest

probe = runpy.run_path(str(Path(__file__).with_name("h4-vm-frequency.py")))


class Frequency(unittest.TestCase):
    def test_host_policy(self):
        files = {"scaling_driver": "cpufreq-dt", "scaling_governor": "performance",
                 "affected_cpus": "0 1 2 3", "scaling_cur_freq": "2500000",
                 "scaling_max_freq": "2500000", "stats/total_trans": "3",
                 "stats/time_in_state": "1500000 200\n2500000 50\n"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = root / "policy0"
            (policy / "stats").mkdir(parents=True)
            for name, value in files.items():
                (policy / name).write_text(value)
            self.assertEqual(probe["snapshot"](root)[:4], [2500000, 3, 50, 200])
            for name, bad in [("scaling_governor", "schedutil"), ("affected_cpus", "0 1"),
                              ("scaling_cur_freq", "1500000"), ("stats/time_in_state", "1500000 20"),
                              ("stats/time_in_state", "2500000 50\n2500000 10")]:
                (policy / name).write_text(bad)
                with self.assertRaises(ValueError):
                    probe["snapshot"](root)
                (policy / name).write_text(files[name])
            (root / "policy1").mkdir()
            with self.assertRaises(ValueError):
                probe["snapshot"](root)

    def test_host_residency(self):
        begin = [2500000, 9, 120, 5, 1.0]
        end = [2500000, 9, 420, 5, 4.0]
        self.assertEqual(probe["verify"](begin, end), 3.0)
        for i, bad in enumerate([1500000, 11, 300, 10, 0]):
            value = list(end)
            value[i] = bad
            with self.assertRaises(ValueError):
                probe["verify"](begin, value)

    def test_guest_registration_needs_matching_kernel_message(self):
        check = probe["registered"]
        row = b"\xff\xff?J72VM fixed KVM policy 2500000 kHz for two virtual CPUs"
        self.assertTrue(check(row, 2500000))
        self.assertFalse(check(row[3:], 2500000))
        for invalid in (row + row, row[:-3], row.replace(b"2500000", b"2400000")):
            with self.assertRaises(ValueError):
                check(invalid, 2500000)

    def test_monitor_needs_successful_boot(self):
        check = probe["monitor"]
        ok = (1000, 88, 65, 4, b"Stopping periodic cpuset reading on boot complete")
        self.assertEqual(check(88, [ok, ok], []), 65)
        for cpu, registry in [([], []), ([(1000, 90, *ok[2:])], []),
                              ([ok, (1000, 88, 66, 6, b"Failed to read CPU info")], []),
                              ([ok], [(1000, 88, 12, 6, b"No service published for: dropbox")])]:
            with self.assertRaises(ValueError):
                check(88, cpu, registry)


class PolicyGuest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        here = Path(__file__).parent
        cls.guest = runpy.run_path(str(here / "h4-vm-policy-guest.py"))
        cls.audit = runpy.run_path(str(here / "audit-h4-policy-boot.py"))

    def test_load_once_only_before_touch(self):
        hook = self.guest["TOUCH"]
        module = bytes(range(256))
        raw = self.guest["overlay"](b"begin\n" + hook + b"end", module)
        self.assertEqual(len(raw) % 512, 0)
        files, _ = self.guest["archive"]["entries"](raw)
        self.assertEqual(files["j72t-preinit"], b"begin\n" + self.guest["COMMAND"] + hook + b"end")
        self.assertEqual(files["j72t-vm-freq.ko"], module)
        for script in (b"", hook*2, self.guest["COMMAND"] + hook):
            with self.assertRaises(ValueError):
                self.guest["overlay"](script, module)
        with self.assertRaises(ValueError):
            self.guest["build"](b"other-guest", module)

    def test_only_complete_ordered_chunks(self):
        tag = b"CpuMonitorService"
        msg = b"Starting debug monitoring"

        def record(seq):
            body = b"\x04" + tag + b"\0" + msg + b"\0"
            return self.audit["HEADER"].pack(1000, 830, 840, seq, 12, 900, len(body)) + body

        sample = record(3) + record(7)
        rows = self.audit["records"](sample)
        self.assertEqual(rows, [(tag, (1000, 830, n, 4, msg)) for n in (3, 7)])
        self.assertEqual(len(self.audit["merge"]([rows, rows])[tag]), 2)
        for bad in (sample[:-1], sample + b"x", record(7)*2, sample + record(6)):
            with self.assertRaises(ValueError):
                self.audit["records"](bad)
        with self.assertRaises(ValueError):
            self.audit["merge"]([rows, [(tag, (1000, 829, 3, 4, msg))]])

    def test_timing_header_crosses_physical_page(self):
        reader = self.audit["logd"]["text_entries"]
        tag = b"SystemServerTiming"
        body = b"\x02" + tag + b"\0OnBootPhase_480_com.android.server.lights.LightsService took to complete: 0ms\0"
        def sample(uid, pid, split=True):
            header = self.audit["HEADER"].pack(uid, pid, 831, 4713, 1798142392, 211941795, len(body))
            return list(reader(bytes(16379 if split else 64)+header+body,tag))
        for uid,pid in ((1902736160,885), (201329679,770)):
            self.assertFalse(sample(uid,pid))
            self.assertEqual(len(sample(uid,pid,False)),1)
        valid = [(tag,r) for r in sample(1000,831)]
        self.assertEqual(len(valid),1)
        with self.assertRaisesRegex(ValueError, "Conflicting retained sequence"):
            self.audit["merge"]([valid,[(tag,r) for r in sample(1000,832)]])

    def test_timing_message_crosses_physical_page(self):
        tag = b"SystemServerTiming"
        prefix = b"\x04" + tag + b"\0OnBootPhase_520_com.and"
        def copies(tail):
            body = prefix + tail + b"\0"
            header = self.audit["HEADER"].pack(1000, 832, 832, 5969, 12, 900, len(body))
            blob = bytes(16384-len(prefix)-len(header)) + header + body
            return [(tag,row) for row in self.audit["logd"]["text_entries"](blob,tag)]
        self.assertFalse(copies(bytes(22)))
        self.assertFalse(copies(b"\x01\x04\x00\x00unrelated"))
        correct = copies(b"roid.server.Service")
        self.assertEqual(len(correct), 1)
        with self.assertRaisesRegex(ValueError, "Conflicting retained sequence"):
            self.audit["merge"]([correct,copies(b"roid.server.Another")])

    def test_compressed_chunk_is_all_or_nothing(self):
        import ctypes as c
        try:
            lib = c.CDLL("libzstd.so.1")
        except OSError:
            self.skipTest("Requires the Linux VM host zstd library")
        lib.ZSTD_compress.argtypes = [c.c_void_p, c.c_size_t, c.c_char_p, c.c_size_t, c.c_int]
        lib.ZSTD_compress.restype = c.c_size_t

        def compress(raw):
            out = c.create_string_buffer(70000)
            count = lib.ZSTD_compress(out, len(out), raw, len(raw), 3)
            self.assertLess(count, len(out))
            return out.raw[:count]

        header = self.audit["HEADER"]
        payload = b"\x04CpuMonitorService\0Starting debug monitoring\0"
        block = b"".join(header.pack(1000, 823, 823, i+1, 3, i, len(payload)) + payload
                         for i in range(65000 // (len(payload) + header.size)))
        result = list(self.audit["compressed"](b"prefix" + compress(block)))
        self.assertEqual(result, [self.audit["records"](block)])
        self.assertTrue(result[0])
        for raw in [compress(block)[:-1], compress(block[:-1]), compress(block[:1024])]:
            self.assertEqual(list(self.audit["compressed"](raw)), [])

    def test_live_and_retained_cpu_must_agree(self):
        records = [(b"ActivityManager", (1000, 830, 1, 4, b"am")),
                   (b"CpuMonitorService", (1000, 830, 2, 4, b"Starting debug monitoring")),
                   (b"CpuMonitorService", (1000, 830, 8, 4, b"Stopping periodic cpuset reading on boot complete"))]
        tags = self.audit["merge"]([records])
        self.assertEqual(self.audit["confirm"](830, tags), (2, 8))
        for extra in ((b"ActivityManager", (1000, 831, 5, 4, b"am")),
                      (b"CpuMonitorService", (1000, 830, 5, 6, b"Failed to initialize")),
                      (b"SystemServiceRegistry", (1000, 830, 5, 6, b"No service published for: dropbox"))):
            with self.assertRaises(ValueError):
                self.audit["confirm"](830, self.audit["merge"]([records, [extra]]))
        with self.assertRaises(ValueError):
            self.audit["confirm"](830, self.audit["merge"]([records[::2]]))

    def test_live_start_text_needs_a_real_system_server_record(self):
        task = b"com.android.systemui"
        msg = b"Start proc 1060:" + task + b"/u0a66 for service {com.android.systemui/.Test}"
        body = b"\x04ActivityManager\0" + msg + b"\0"
        check = self.audit["service_start"]
        buf = bytes(80) + self.audit["HEADER"].pack(1000, 827, 828, 6628, 8, 10, len(body)) + body
        pos = buf.index(task)
        self.assertEqual(check(buf, pos, task, 827), (1000, 827, 6628, 4, msg))
        self.assertIsNone(check(buf, pos, task, 828))
        for data in (body, buf[:-1], buf.replace(b"1060", b"0000"), buf.replace(b"proc", b"test")):
            self.assertIsNone(check(data, data.index(task), task, 827))
        seen = []
        rows = list(self.audit["logd"]["process_events"](buf, 827, task, on_occurrence=seen.append))
        self.assertEqual(rows, [])
        self.assertEqual(seen, [pos, buf.rindex(task)])

    def test_systemui_event_text_and_owner(self):
        component = b"{com.android.systemui/com.android.systemui.wallpapers.ImageWallpaper}"
        start = (21, 1041, 10067, b"service", component)
        bound = (24, 1041, None, None, None)
        data = [(b"ActivityManager", (1000, 830, 22, 4,
                                     b"Start proc 1041:com.android.systemui/u0a67 for service " + component)),
                (b"SystemUIBootTiming", (10067, 1041, 31, 2, b"StartServices took to complete: 1280ms"))]
        check = self.audit["identity"]
        tags = self.audit["merge"]([data])
        self.assertEqual(check(830, [start, bound], tags), (1041, 21, 24, 31, 1280))
        for bad in ([bound], [start], [start, (22, *bound[1:])], [start, (32, *bound[1:])],
                    [(21, 1041, 10068, *start[3:]), bound], [start, bound, (25, *bound[1:])]):
            with self.assertRaises(ValueError):
                check(830, bad, tags)
        for group in ([data[0]], [data[1]], [*data, (b"ActivityManager",
                      (1000, 830, 32, 5, b"Process com.android.systemui has died"))]):
            with self.assertRaises(ValueError):
                check(830, [start, bound], self.audit["merge"]([group]))


if __name__ == "__main__":
    unittest.main()
