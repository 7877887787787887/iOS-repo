"""Exercise the log verifier independently of the Android guest."""
from pathlib import Path
import runpy
import unittest


probe = runpy.run_path(str(Path(__file__).with_name("verify-pvr-pitch-vm.py")))
warm = runpy.run_path(str(Path(__file__).with_name("verify-pvr-warm-vm.py")))
check = probe["check"]
header = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))["HEADER"]


def fixture(mode):
    rows = []

    def add(tag, msg, level=4):
        rows.append((10045, 2043, 100 + len(rows), level, tag, msg))

    add("J72AppBuffer", "PASS real RGBA and RGBX hardware buffers uid=10045")
    for w, h, pitch in ((1536, 48, 6144), (1233, 48, 5120), (1536, 2048, 6144)):
        for fmt in (1, 5):
            name = f"format={fmt} width={w} height={h}"
            status = f"image={pitch} result=0 stage=0"
            if mode.startswith("bind"):
                add("J72PvrBind", name + " rollback=0 maps=2 unmaps=2 frees=2 stage=0")
                if mode == "bind_control":
                    add("J72PvrBind", name + " rollback=1 maps=2 unmaps=2 frees=3 stage=24")
                    status = f"image={pitch} result=0 stage=24"
                else:
                    add("J72PvrBind", name + " rollback=1 maps=2 unmaps=1 frees=2 stage=0")
            if mode == "control" and w == 1233:
                status = "image=4932 result=-1000072003 stage=13"
            add("J72PvrPitch", f"{name} ahb={pitch} {status}")
    if mode.endswith("control"):
        stage = 113 if mode == "control" else 124
        add("J72AppPvrBridge", f"UNAVAILABLE app ICD mapper lookup stage={stage} uid=10045", 5)
    else:
        add("J72AppPvrBridge", "PASS app ICD mapper lookup valid and wrong-pitch rejected uid=10045")
        add("J72AppPvrImport", "PASS app ICD real AHB import with simulated winsys uid=10045")
    return rows


class PitchVerifier(unittest.TestCase):
    def test_import_payload_crossing_page_needs_unique_evidence(self):
        data = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
        read = lambda buf: list(data["app_entries"](buf, b"J72AppPvrImport"))
        bridge, result = (b"\x04" + tag.encode() + b"\0" + msg.encode() + b"\0"
                          for _, _, _, _, tag, msg in fixture("bind")[-2:])
        page = 16384

        def item(seq, body, ns=5):
            return header.pack(10045, 24, 24, seq, 123, ns, len(body)) + body

        neighbors = b"".join(item(i, b"\x04Service\0event\0") for i in (18, 19, 20))
        for cut in (len(b"\x04J72AppPvrImport\0"), 31, len(result)-1):
            front = item(14, bridge) + item(15, result)[:header.size+cut]
            back = result[cut:] + neighbors
            mem = bytearray(4*page)
            mem[page-len(front):page] = front
            # A misleading physical neighbour with a NUL in the right place.
            mem[page:page+len(result)-cut] = b"\x99"*(len(result)-cut-1) + b"\0"
            mem[2*page:2*page+len(back)] = back
            self.assertEqual(read(mem), [(header.unpack_from(item(15, result)), result)])
            changed = mem.copy()
            changed[page-cut+18 if cut > 18 else 2*page+18-cut] = ord("X")
            self.assertNotEqual(read(changed)[0][1], result)
            for offset in (page-len(front), 2*page+len(result)-cut-1, 2*page+len(back)-1):
                bad = mem.copy()
                bad[offset] ^= 1
                with self.assertRaisesRegex(ValueError, "split import payload"):
                    read(bad)
            mem[3*page:3*page+len(back)] = back
            with self.assertRaisesRegex(ValueError, "split import payload"):
                read(mem)

    def test_split_buffer_header_requires_same_uid_and_both_neighbors(self):
        reader = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
        previous = b"\x03System\0diagnostic event\0"
        payload = b"\x04J72AppBuffer\0PASS real RGBA and RGBX hardware buffers uid=10042\0"
        after = b"\x04J72AppLayers\0PASS allocate format=22 uid=10042\0"
        fields = (10042, 1918, 1918, 15469, 1798142404, 873000011, len(payload))

        def read(cut=16, user=1000, uid=10042, seq=15470, duplicate=False, prior_ns=865255473):
            first = header.pack(user, 839, 1005, 15468, 1798142404, prior_ns, len(previous))+previous
            second = header.pack(*fields)+payload
            last = header.pack(uid, 1918, 1918, seq, 1798142404, 873709899, len(after))+after
            buf = bytearray(65536)
            prefix, suffix = first+second[:cut], second[cut:]+last
            buf[16384-len(prefix):16384] = prefix
            buf[32768:32768+len(suffix)] = suffix
            if duplicate:
                buf[65536-len(prefix):] = prefix
            return list(reader["app_entries"](buf, b"J72AppBuffer"))

        for cut in (12, 16, 21, 29):
            self.assertEqual(read(cut), [(fields, payload)])
        for bad in (dict(cut=11), dict(user=1001), dict(uid=10043), dict(seq=15471),
                    dict(prior_ns=880000000), dict(duplicate=True)):
            with self.assertRaisesRegex(ValueError, "split app buffer"):
                read(**bad)

    def test_split_import_header_requires_unique_mapper_and_next_record(self):
        reader = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
        bridge = (b"\x04J72AppPvrBridge\0PASS app ICD mapper lookup valid and "
                  b"wrong-pitch rejected uid=10041\0")
        payload = (b"\x04J72AppPvrImport\0PASS app ICD real AHB import with "
                   b"simulated winsys uid=10041\0")
        later = b"\x05Scanner\0next record\0"
        fields = (10041, 1926, 1926, 15971, 1798142405, 447902046, len(payload))

        def fixture(cut=3, uid=10041, order=15974, ns=533664102, duplicate=False):
            first = header.pack(uid, 1926, 1926, 15970, 1798142405, 447857769, len(bridge))+bridge
            second = header.pack(*fields)+payload
            last = header.pack(10094, 1462, 1656, order, 1798142405, ns, len(later))+later
            buf = bytearray(65536)
            prefix, suffix = first+second[:cut], second[cut:]+last
            buf[16384-len(prefix):16384] = prefix
            buf[32768:32768+len(suffix)] = suffix
            if duplicate:
                buf[65536-len(prefix):] = prefix
            return buf

        def read(mem):
            return reader["app_entries"](mem, b"J72AppPvrImport")
        for cut in (1, 3, 8, 19, 29):
            mem = fixture(cut)
            self.assertEqual(list(read(mem)), [(fields, payload)])
            # The unrelated physical page before the suffix has no bearing on the UID.
            mem[32765:32768] = b"xyz"
            self.assertEqual(list(read(mem)), [(fields, payload)])
        for bad in (dict(uid=10042), dict(order=15971), dict(ns=447000000),
                    dict(ns=900000000), dict(duplicate=True)):
            with self.assertRaisesRegex(ValueError, "split import header"):
                list(read(fixture(**bad)))
        self.assertEqual(list(read(header.pack(*fields)+payload)), [(fields, payload)])

    def test_warm_trace_split_preserves_result_and_requires_a_neighbour(self):
        for outcome in (b"timeout", b"resolved"):
            data = (b"\x04J72M5Trace\x00fourcc=34324241 width=128 height=128 pitch=512 "
                    b"first=1 delay_us=0 limit_ms=150 elapsed_us=160070 result=" + outcome + b"\0")
            after = (b"\x04J72M5Time\x00first=1 limit_ms=150 elapsed_us=160112 result="
                     + outcome + b"\0")
            first = header.pack(1000, 1422, 1422, 11222, 72, 8000, len(data)) + data[:70]
            tail = data[70:] + header.pack(1000, 1422, 1422, 11223, 72, 9000, len(after)) + after
            mem = bytearray(65536)
            mem[16384-len(first):16384] = first
            mem[32768:32768+len(tail)] = tail
            records = list(warm["read"](mem))
            self.assertEqual(len(records), 2)
            trace = next(row for row in records if row[4] == "J72M5Trace")
            self.assertTrue(trace[5].endswith("result=" + outcome.decode()))
            mem[32768+len(data)-70+12] ^= 1
            with self.assertRaisesRegex(ValueError, "Unresolved timing"):
                list(warm["read"](mem))

    def test_delayed_lookup_same_app_result_and_recovery(self):
        for mode, (delay, limit, result) in warm["MODES"].items():
            rows = fixture("bind")
            if mode != "delay":
                rows[7:10] = [(*rows[9][:-1], warm["TARGET"] + " result=-1000072003 stage=13")]
                rows[-2:] = [(*rows[-2][:3], 5, "J72AppPvrBridge",
                              "UNAVAILABLE app ICD mapper lookup stage=113 uid=10045")]
            elapsed = delay + 50 if result == "resolved" else 1000 * limit + 500
            msg = ("fourcc=34324241 width=1233 height=48 pitch=5120 first=0 "
                   f"delay_us={delay} limit_ms={limit} elapsed_us={elapsed} result={result}")
            rows = [(*r[:2], r[2]*10, *r[3:]) for r in rows]
            trace = (10045, 2043, 1065, 4, "J72M5Trace", msg)
            self.assertEqual(warm["check"](rows + [trace], mode), elapsed)
            for index, bad in ((0, 10046), (1, 2044), (2, 1091), (3, 5),
                               (5, msg.replace("5120", "5116")),
                               (5, msg.replace(f"elapsed_us={elapsed}", "elapsed_us=100"))):
                damaged = list(trace)
                damaged[index] = bad
                with self.assertRaises(ValueError):
                    warm["check"](rows + [tuple(damaged)], mode)
            with self.assertRaises(ValueError):
                warm["check"](rows[:-2] + [trace], mode)
            with self.assertRaises(ValueError):
                warm["check"](rows + [trace, (*trace[:2], 1066, *trace[3:])], mode)

    def test_allocation_failure_precedes_missing_bind_count(self):
        rows = fixture("bind")
        error = "format=1 width=1233 height=48 ahb=5120 image=5120 result=-1000072003 stage=13"
        rows[7:10] = [(*rows[9][:-1], error)]
        rows[-2:] = [(*rows[-2][:3], 5, "J72AppPvrBridge",
                      "UNAVAILABLE app ICD mapper lookup stage=113 uid=10045")]
        with self.assertRaisesRegex(ValueError, "Image probe failed at logd sequence 109, " + error):
            check(rows, bind=True)
        rows[7] = (*rows[7][:-1], error.replace("stage=13", "stage=0"))
        with self.assertRaisesRegex(ValueError, "Expected 21 records, found 18"):
            check(rows, bind=True)

    def test_split_bind_requires_mesa_and_preserves_failure(self):
        for stage in (0, 5):
            record = (b"\x04J72PvrBind\0format=1 width=1233 height=48 rollback=0 maps=2 unmaps=2 "
                      + f"frees=2 stage={stage}".encode() + b"\0")
            after = b"\x05MESA\0Gralloc doesn't support lock_ycbcr (video buffers won't be supported)\0"
            first = header.pack(10045, 1968, 1968, 15148, 65, 15100, len(record)) + record[:-7]
            last = record[-7:] + header.pack(10045, 1968, 1968, 15149, 65, 15200, len(after)) + after
            mem = bytearray(65536)
            mem[16384-len(first):16384] = first
            mem[32768:32768+len(last)] = last
            rows = list(probe["records"](mem))
            self.assertEqual(len(rows), 1)
            self.assertTrue(rows[0][-1].endswith(f"stage={stage}"))
            mem[32768+7+12] ^= 1
            self.assertNotIn(rows[0], list(probe["records"](mem)))

    def test_split_pitch_ignores_plausible_adjacent_page(self):
        suffix = b"\x05MESA\0Gralloc doesn't support lock_ycbcr (video buffers won't be supported)\0"
        for stage in (0, 5):
            payload = (b"\x04J72PvrPitch\0format=1 width=1233 height=48 ahb=5120 image=5120 "
                       + f"result=0 stage={stage}".encode() + b"\0")
            head = header.pack(10042, 1928, 1928, 15738, 65, 8100, len(payload)) + payload[:-6]
            tail = payload[-6:] + header.pack(10042, 1928, 1928, 15739, 65, 8300, len(suffix)) + suffix
            mem = bytearray(65536)
            mem[16384-len(head):16384] = head
            mem[16384:16390] = b"age=0\0"
            mem[32768:32768+len(tail)] = tail
            row, = probe["records"](mem)
            self.assertEqual(row[2:5], (15738, 4, "J72PvrPitch"))
            self.assertTrue(row[5].endswith(f"stage={stage}"))
            mem[32768+6+12] ^= 1
            self.assertFalse(list(probe["records"](mem)))
            mem[32768+6+12] ^= 1
            mem[49152:49152+len(tail)] = tail
            self.assertFalse(list(probe["records"](mem)))

    def test_split_mapper_header_needs_both_neighbours(self):
        rows = fixture("bind")[-3:]
        def record(row):
            uid, pid, seq, level, tag, msg = row
            body = bytes([level]) + tag.encode() + b"\0" + msg.encode() + b"\0"
            return header.pack(uid, pid, pid, seq, 79, 10000*seq, len(body)) + body
        pitch, bridge, imported = map(record, rows)
        mem = bytearray(4*16384)
        prefix = pitch + bridge[:13]
        suffix = bridge[13:] + imported
        mem[16384-len(prefix):16384] = prefix
        mem[32768:32768+len(suffix)] = suffix
        read = probe["records"]
        self.assertEqual(sorted(set(read(mem))), rows)
        for p in (16384-len(prefix)+12, 16384-9, 32768+3, 32768+15,
                  32768+len(bridge)-13+8, 32768+len(bridge)-13+12):
            mem[p] ^= 1
            self.assertNotIn(rows[1], list(read(mem)))
            mem[p] ^= 1
        mem[65536-len(prefix):65536] = prefix
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            list(read(mem))

    def test_mapper_payload_split_requires_immediate_import(self):
        rows = fixture("bind")[-2:]
        def record(row):
            uid, pid, seq, level, tag, msg = row
            body = bytes([level]) + tag.encode() + b"\0" + msg.encode() + b"\0"
            return header.pack(uid, pid, pid, seq, 79, 10000*seq, len(body)) + body
        bridge, imported = map(record, rows)
        for cut in (header.size+17, header.size+27, len(bridge)-2):
            mem = bytearray(65536)
            start = 16384-cut
            mem[start:16384] = bridge[:cut]
            tail = bridge[cut:] + imported
            mem[32768:32768+len(tail)] = tail
            # Unrelated bytes at the next physical address may look complete.
            mem[16384:16384+len(bridge)-cut] = b"x"*(len(bridge)-cut-1) + b"\0"
            self.assertEqual(list(probe["records"](mem)), rows)
            second = 32768+len(bridge)-cut
            for i in (start, start+4, start+8, start+12, start+28, 32768, second-2,
                      second, second+4, second+8, second+12, second+30, second+len(imported)-2):
                bad = bytearray(mem)
                bad[i] ^= 1
                self.assertNotIn(rows[0], list(probe["records"](bad)), (cut, i))
            mem[49152:49152+len(tail)] = tail
            self.assertNotIn(rows[0], list(probe["records"](mem)))

    def torn_record(self, split=7, *, tail_extra=0, seq=15047, tid=2028,
                    nsec=18553784, frees=2):
        page = 16384
        buf = bytearray(4*page)
        bind = (b"\x04J72PvrBind\0format=5 width=1536 height=2048 rollback=1 maps=2 unmaps=1 "
                + f"frees={frees} stage=0".encode() + b"\0")
        pitch = (b"\x04J72PvrPitch\0format=5 width=1536 height=2048 ahb=6144 image=6144 "
                 b"result=0 stage=0\0")
        begin = header.pack(10041, 2028, 2028, 15046, 1798142410, 18491229, len(bind))
        end = header.pack(10041, 2028, tid, seq, 1798142410, nsec, len(pitch))
        buf[page - split - header.size:page] = begin + bind[:split]
        body = bind[split:] + bytes(tail_extra) + end + pitch
        buf[2*page:2*page+len(body)] = body
        return buf

    def test_bind_split_only_with_unique_contiguous_pitch(self):
        size = header.unpack_from(self.torn_record(), 16384 - 7 - header.size)[-1]
        for split in range(5, size):
            rows = list(probe["split_bind_records"](self.torn_record(split), header))
            self.assertEqual(rows, [(10041, 2028, 15046, 4, "J72PvrBind",
                                     "format=5 width=1536 height=2048 rollback=1 maps=2 "
                                     "unmaps=1 frees=2 stage=0")])
        for kw in (dict(split=size), dict(split=4), dict(tail_extra=1), dict(tid=2029), dict(seq=15048),
                   dict(nsec=18491228), dict(nsec=300000000)):
            self.assertFalse(list(probe["split_bind_records"](self.torn_record(**kw), header)))
        dup = self.torn_record()
        dup[3*16384:] = dup[2*16384:3*16384]
        with self.assertRaises(ValueError):
            list(probe["split_bind_records"](dup, header))

    def test_torn_rollback_preserves_the_actual_error(self):
        broken = list(probe["split_bind_records"](self.torn_record(split=51, frees=3), header))
        self.assertIn("frees=3", broken[0][-1])
        rows = fixture("bind")
        rows[-4] = (*rows[-4][:-1], broken[0][-1])
        with self.assertRaises(ValueError):
            check(rows, bind=True)

    def torn_header(self, cut, *, prev_tid=2028, seq=15045, ns=17100000, length=None, frees=2):
        page = 16384
        buf = bytearray(4*page)
        # Move the same serialized middle record across the boundary,
        # preserving the next full Pitch header on the second page.
        source = self.torn_record(split=7, frees=frees)
        body = source[page-7-header.size:page] + source[2*page:2*page+256]
        msg = b"\x04MESA\0Using fallback gralloc implementation\0"
        previous = header.pack(10041, 2028, prev_tid, seq, 1798142410, ns,
                               len(msg) if length is None else length) + msg
        buf[page-cut-len(previous):page] = previous + body[:cut]
        buf[2*page:2*page+len(body)-cut] = body[cut:]
        return buf

    def test_header_split_requires_both_neighbours(self):
        split = probe["split_bind_records"]
        expected = list(split(self.torn_record(), header))
        for cut in range(1, header.size):
            self.assertEqual(list(split(self.torn_header(cut), header)), expected)
        for kw in (dict(prev_tid=39), dict(seq=15046), dict(ns=19000000), dict(length=43)):
            self.assertFalse(list(split(self.torn_header(11, **kw), header)))
        for offset in (16384-12, 16384-5, 2*16384+1, 2*16384+18):
            damaged = self.torn_header(11)
            damaged[offset] ^= 1
            self.assertFalse(list(split(damaged, header)))
        wrong = list(split(self.torn_header(11, frees=3), header))
        self.assertIn("frees=3", wrong[0][-1])
        duplicate = self.torn_header(11)
        duplicate[3*16384:] = duplicate[:16384]
        with self.assertRaises(ValueError):
            list(split(duplicate, header))

    def test_modes_require_their_own_evidence(self):
        modes = ("", "control", "bind", "bind_control")
        for mode in modes:
            rows = fixture(mode)
            for selected in modes:
                options = {selected: True} if selected else {}
                with self.subTest(mode=mode, selected=selected):
                    if mode == selected:
                        self.assertEqual(check(list(reversed(rows)) + rows, **options), rows)
                    else:
                        with self.assertRaises(ValueError):
                            check(rows, **options)

    def test_missing_mixed_or_corrupt_bind_records(self):
        rows = fixture("bind")
        for i in range(len(rows)):
            with self.assertRaises(ValueError):
                check(rows[:i] + rows[i+1:], bind=True)
        for k, value in enumerate((10046, 2044, 101, 5, "J72PvrPitch",
                                   rows[2][-1].replace("frees=2", "frees=3"))):
            changed = list(rows[2])
            changed[k] = value
            with self.subTest(column=k), self.assertRaises(ValueError):
                check(rows[:2] + [tuple(changed)] + rows[3:], bind=True)
        with self.assertRaises(ValueError):
            check(rows, bind=True, bind_control=True)


if __name__ == "__main__":
    unittest.main()
