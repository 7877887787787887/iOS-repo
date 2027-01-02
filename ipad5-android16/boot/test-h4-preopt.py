"""Fault tests for the J72t preopt archive and corresponding Android runtime records."""
import io
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch
import zipfile

here = Path(__file__).resolve().parent
export = runpy.run_path(str(here / "export-h4-preopt.py"))
vm = runpy.run_path(str(here / "verify-preopt-vm.py"))
pre = vm["pre"]


class Preopt(unittest.TestCase):
    def test_split_arts_writer_cannot_claim_a_second_identity(self):
        d = vm["ui"]["decoder"]
        data = b"\x04artd\0GetBestInfo: BookmarkProvider\0"
        def entry(uid, pid):
            return d["HEADER"].pack(uid, pid, 960, 4047, 42, 12345, len(data)) + data
        real = entry(1082, 955)
        torn = entry(0, 768)
        pad = bytes(16384-5)
        read = lambda m: list(d["text_entries"](m, b"artd"))
        self.assertEqual(read(pad+torn), [])
        self.assertEqual(read(pad+torn+real), read(real))
        self.assertEqual(len(read(torn+real)), 2)
        self.assertEqual(len(read(pad+entry(1082, 956)+real)), 2)

    def test_split_art_service_zero_tail_is_not_a_second_record(self):
        d = vm["ui"]["decoder"]
        prefix = b"\x04ArtService\0Dexopt "
        body = prefix + b"result: one\0"
        header = d["HEADER"].pack(1000, 835, 973, 3972, 21, 500, len(body))
        start = bytes(16384-len(header)-len(prefix)) + header
        self.assertFalse(list(d["text_entries"](start+prefix+bytes(12), b"ArtService")))
        rows = list(d["text_entries"](start+body+header+prefix+b"result: two\0", b"ArtService"))
        self.assertEqual([r[-1] for r in rows], [b"Dexopt result: one", b"Dexopt result: two"])

    def test_live_and_retained_art_require_two_consistent_anchors(self):
        join = vm["join_art"]
        daemon = (1082, 956, 4117, 4, b"GetBestInfo: one")
        result = (1000, 841, 4119, 4, b"Dexopt result: one")
        prior = (1082, 956, 4100, 4, b"GetBestInfo: earlier")
        live = 841, {daemon, prior}, {result}
        self.assertEqual(join(841, live, {daemon}, {result}), live[1:])
        with self.assertRaisesRegex(ValueError, "sequence 4100") as problem:
            join(841, live, {daemon, (*prior[:4], b"private payload")}, {result})
        self.assertNotIn("private payload", str(problem.exception))
        self.assertIn("(1082, 956, 4, 15, False, True)", str(problem.exception))
        for server, art, records in ((842, {daemon}, {result}), (841, set(), {result}),
                                     (841, {daemon}, set()),
                                     (841, {daemon, (*prior[:4], b"conflict")}, {result})):
            with self.assertRaises(ValueError):
                join(server, live, art, records)

    def test_compressed_first_boot_stream_requires_unique_resident_anchor(self):
        header = vm["ui"]["decoder"]["HEADER"]
        def entry(uid, pid, tid, seq, body):
            return header.pack(uid, pid, tid, seq, 400, seq*5000, len(body)) + body
        info = (b"\x04artd\0GetBestInfo: odex next to the dex file (/system/app/Test/oat/arm64/Test.odex)"
                b" is kOatUpToDate with filter 'verify' executable 'false'\0")
        start = entry(1000, 840, 840, 81, b"\x04ArtService\0Dexopting 96 packages with reason=first-boot\0")
        daemon = entry(1082, 960, 960, 82, b"\x04artd\0Starting artd\0")
        check = entry(1082, 960, 967, 83, info)
        done = entry(1082, 960, 967, 84, vm["ART_SKIP"])
        report = entry(1000, 840, 855, 85, b"\x04ArtService\0Dexopt result: example\0")
        split = entry(1082, 960, 967, 86, info)
        tail = entry(1082, 960, 967, 87, vm["ART_SKIP"])
        data = start+daemon+check+done+report+split[:-42]
        page = bytes(16384-len(data))+data
        live = (split[-42:]+tail).ljust(16384, b"\0")
        recover = vm["recover_art_prefix"]
        art, reports = recover(live, 840, 960, [page])
        self.assertEqual(sorted(x[2] for x in art), [82,83,84,86,87])
        self.assertEqual(sorted(x[2] for x in reports), [81,85])
        for index in (0, len(start)+4, len(start+daemon)+12, len(data)-len(split)+42+8, -1):
            damaged = bytearray(page)
            damaged[len(page)-len(data)+index if index >= 0 else -1] ^= 1
            with self.assertRaises(ValueError):
                recover(live, 840, 960, [bytes(damaged)])
        for first, second in (([], live), ([page,page], live), ([page], live+live),
                              ([page], live[:42]), ([page], b"x"+live[1:]),
                              ([page[:-1]], live)):
            with self.assertRaises(ValueError):
                recover(second, 840, 960, first)
        with self.assertRaises(ValueError):
            recover(live, 841, 960, [page])
        with self.assertRaises(ValueError):
            recover(live, 840, 961, [page])

    def test_zstd_reader_keeps_only_complete_art_pages(self):
        import ctypes as c
        lib = c.CDLL("libzstd.so.1")
        lib.ZSTD_compress.argtypes = [c.c_void_p,c.c_size_t,c.c_char_p,c.c_size_t,c.c_int]
        lib.ZSTD_compress.restype = c.c_size_t
        def pack(data):
            buf = c.create_string_buffer(32768)
            n = lib.ZSTD_compress(buf, len(buf), data, len(data), 1)
            self.assertLess(n, len(buf))
            return buf.raw[:n]
        art = b"\x04ArtService\0record\0\x04artd\0record\0".ljust(16384, b"\0")
        frame = pack(art)
        read = vm["compressed_art_pages"]
        self.assertEqual(list(read(pack(art[:-1])+pack(bytes(16384))+frame+frame[:-1])), [art])
        self.assertEqual(list(read(b"\x28\xb5\x2f\xfd"+bytes(48))), [])

    def test_last_result_crossing_page_before_system_startup(self):
        header = vm["ui"]["decoder"]["HEADER"]
        path = next(p for p in pre["locations"]() if p.endswith("/DeviceLockController.apk"))
        oat = (pre["OAT"] + pre["encoded"](path) + ".odex").encode()
        info = (b"\x04artd\0GetBestInfo: odex next to the dex file (" + oat +
                b") is kOatUpToDate with filter 'verify' executable 'false'\0")
        def entry(uid, pid, tid, seq, data):
            return header.pack(uid, pid, tid, seq, 501, seq*1000, len(data)) + data
        result = (vm["RESULT_PREFIX"] + b"[packageName = com.android.devicelockcontroller] "
                  b"DexContainerFileDexoptResult{dexContainerFile=" + path.encode() +
                  b", primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, status=SKIPPED, "
                  b"dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, sizeBytes=0}\0")
        cut = result.index(b"Controller@")+4
        head = (entry(1082, 981, 994, 5501, info) + entry(1082, 981, 994, 5502, vm["ART_SKIP"])
                + entry(1000, 851, 979, 5503, result)[:header.size+cut])
        middle = (b"\x04HidlServiceManagement\0Trying to get transport of android.hardware.oemlock@1.0::"
                  b"IOemLock/default without hwservicemanager\0")
        tail = (result[cut:] + entry(1000, 851, 851, 5533, middle)
                + entry(1000, 851, 851, 5568, b"\x03ConnectivityModuleConnector\0Network stack init\0")
                + entry(1000, 851, 851, 5571, b"\x03NetworkStackClient\0Network stack init\0"))
        mem = bytearray(65536)
        mem[16384-len(head):16384] = head
        mem[32768:32768+len(tail)] = tail
        start = 16384-cut
        fields = header.unpack_from(mem, start-header.size)
        check = vm["art_continuation"]
        self.assertEqual(check(mem, start, fields), result)
        other = (vm["RESULT_PREFIX"] + b"[packageName = com.android.captiveportallogin] "
                 b"DexContainerFileDexoptResult{dexContainerFile=/system/app/CaptivePortalLogin/"
                 b"CaptivePortalLogin.apk, primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, "
                 b"status=SKIPPED, dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, sizeBytes=0, "
                 b"sizeBeforeBytes=0, extendedStatusFlags=[]}\0")
        for pid, tid, order, data, expected in (
                (851, 980, 5501, other, result), (851, 979, 5501, other, None),
                (852, 980, 5501, other, None), (851, 980, 5500, other, None),
                (851, 980, 5501, other.replace(b"SKIPPED", b"FAILED"), None)):
            interleaved = (entry(1082, 981, 994, 5500, info) + entry(1000, pid, tid, order, data)
                           + head[header.size+len(info):])
            pages = bytearray(mem)
            pages[16384-len(interleaved):16384] = interleaved
            self.assertEqual(check(pages, start, fields), expected)
        warning = b"\x05HWUI\0Image decoding logging dropped!\0"
        # Another guest split the final record after the first six
        # bytes of its tag. No adjacent ART daemon entry was available.
        partial = head[:-cut] + result[:6]
        suffix = result[6:] + tail[len(result)-cut:]
        split = bytearray(65536)
        split[16384-len(partial):16384] = partial
        split[32768:32768+len(suffix)] = suffix
        recover = vm["split_result_prefixes"]
        self.assertEqual(list(recover(split, 851)), [(1000,851,5503,4,result[12:-1])])
        for offset in (16384-2, 32768, 32768+suffix.index(b"/apex/"), 32768+suffix.index(middle)):
            bad = bytearray(split)
            bad[offset] ^= 1
            self.assertFalse(list(recover(bad, 851)))
        split[49152:49152+len(suffix)] = suffix
        self.assertFalse(list(recover(split, 851)))
        # The observed split bisected the APEX directory name, before
        # either the APK name or its SKIPPED result was available.
        short = result.index(b"devicelock/", result.index(b"/apex/")) + 8
        prefix = head[:len(head)-cut+short]
        for uid, pid, tid, seq, body, expected in (
                (1003, 808, 818, 5523, warning, result),
                (1000, 808, 818, 5523, warning, None),
                (1003, 851, 818, 5523, warning, None),
                (1003, 808, 808, 5523, warning, None),
                (1003, 808, 818, 5533, warning, None),
                (1003, 808, 818, 5503, warning, None),
                (1003, 808, 818, 5523, warning.replace(b"dropped", b"ignored"), None)):
            fragment = result[short:] + entry(uid, pid, tid, seq, body) + tail[len(result)-cut:]
            test = bytearray(65536)
            test[16384-len(prefix):16384] = prefix
            test[32768:32768+len(fragment)] = fragment
            self.assertEqual(check(test, 16384-short, fields), expected)
            test[49152:49152+len(fragment)] = fragment
            self.assertIsNone(check(test, 16384-short, fields))
        gc = (b"\x04system_server\0Background concurrent mark compact GC freed 30MB AllocSpace bytes, "
              b"203(11MB) LOS objects, 44% free, 10MB/18MB, paused 657us,1.144ms total 117.823ms\0")
        for pid, tid, seq, message, expected in (
                (851, 859, 5519, gc, result), (852, 859, 5519, gc, None),
                (851, 851, 5519, gc, None), (851, 859, 5533, gc, None),
                (851, 859, 5519, gc.replace(b"freed", b"other"), None)):
            page = result[cut:] + entry(1000, pid, tid, seq, message) + tail[len(result)-cut:]
            test = bytearray(mem)
            test[32768:32768+len(page)] = page
            self.assertEqual(check(test, start, fields), expected)
        # Trial 711 split the prefix after "[pa" and placed one GC after
        # the HIDL lookup. Keep both main-thread network messages intact.
        short = len(vm["RESULT_PREFIX"])+3
        first = head[:-cut]+result[:short]
        rest = tail[len(result)-cut+header.size+len(middle):]
        for pid, tid, seq, message, expected in (
                (851, 859, 5542, gc, result), (852, 859, 5542, gc, None),
                (851, 851, 5542, gc, None), (851, 859, 5533, gc, None),
                (851, 859, 5568, gc, None), (851, 859, 5542, gc[:-1], None)):
            event = entry(1000, pid, tid, seq, message)
            anchor = entry(1000, 851, 851, 5533, middle)
            for before, suffix, verdict in (
                    (b"", rest, expected), (entry(1000, 851, 859, 5510, gc), rest, None),
                    (b"", rest[:-1]+b"X", None)):
                page = result[short:]+before+anchor+event+suffix
                test = bytearray(65536)
                test[16384-len(first):16384] = first
                test[32768:32768+len(page)] = page
                self.assertEqual(check(test, 16384-short, fields), verdict)
                test[49152:49152+len(page)] = page
                self.assertIsNone(check(test, 16384-short, fields))
        for off in (16384-len(head), start-header.size-2, start-1, 32768,
                    32768+len(result)-cut+4, 32768+len(result)-cut+18,
                    32768+tail.index(b"ConnectivityModuleConnector"), 32768+len(tail)-2):
            bad = bytearray(mem)
            bad[off] ^= 1
            self.assertIsNone(check(bad, start, fields), off)
        mem[49152:49152+len(tail)] = tail
        self.assertIsNone(check(mem, start, fields))

    def test_split_daemon_after_gc_requires_the_exact_package_decision(self):
        header = vm["ui"]["decoder"]["HEADER"].pack
        path = next(p for p in pre["locations"]() if p.endswith("/OsuLogin.apk"))
        odex = (pre["OAT"] + pre["encoded"](path) + ".odex").encode()
        info = (b"\x04artd\0GetBestInfo: odex next to the dex file (" + odex +
                b") is kOatUpToDate with filter 'verify' executable 'false'\0")
        def entry(tid, seq, body, system=False):
            uid, pid = (1000, 837) if system else (1082, 957)
            return header(uid, pid, tid, seq, 400, seq*1000, len(body)) + body
        gc = b"\x04system_server\0Background concurrent mark compact GC freed 37MB\0"
        result = (vm["RESULT_PREFIX"] + b"DexContainerFileDexoptResult{dexContainerFile=" +
                  path.encode() + b", primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, "
                  b"status=SKIPPED, dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, other=0}\0")
        first = entry(848, 4629, gc, True) + entry(968, 4630, info)[:-114]
        other = result.replace(b"OsuLogin", b"OtherApp")
        tail = (info[-114:] + entry(965, 4631, info.replace(b"OsuLogin", b"OtherApp"))
                + entry(965, 4632, vm["ART_SKIP"]) + entry(957, 4633, info)
                + entry(957, 4634, b"\x04artd\0Should not recompile: current filter is better\0")
                + entry(956, 4635, other, True) + entry(953, 4636, other, True)
                + entry(968, 4637, vm["ART_SKIP"]) + entry(954, 4638, result, True))
        data = bytearray(65536)
        data[16384-len(first):16384] = first
        data[32768:32768+len(tail)] = tail
        check = vm["split_artd"]
        self.assertEqual(list(check(data, 837)), [(1082, 957, 4630, 4, info[6:-1])])
        self.assertFalse(list(check(data, 838)))
        for offset in (16384-len(first), 16383, 32768, 32768+114+12,
                       32768+tail.rfind(b"OsuLogin"), 32768+tail.rfind(vm["ART_SKIP"])-22,
                       32768+tail.rfind(b"status=SKIPPED"), 32768+tail.rfind(vm["RESULT_PREFIX"])-26):
            bad = bytearray(data)
            bad[offset] ^= 1
            self.assertFalse(list(check(bad, 837)), offset)
        data[49152:49152+len(tail)] = tail
        self.assertFalse(list(check(data, 837)))

    def test_start_header_and_text_must_agree_for_on_hold_process(self):
        d = vm["ui"]["decoder"]
        name = b"android.ext.services"
        def record(seq, msg):
            return d["HEADER"].pack(1000, 837, 868, seq, 50, seq*1000, len(msg)) + msg
        import struct
        start = struct.pack("<IBBBiBiBi", 30014, 3, 6, 0, 0, 0, 1405, 0, 10099)
        for part in (name, b"on-hold", b""):
            start += struct.pack("<BI", 2, len(part)) + part
        bound = struct.pack("<IBBBiBiBI", 30010, 3, 3, 0, 0, 0, 1405, 2, len(name)) + name
        text = b"\x04ActivityManager\0Start proc 1405:android.ext.services/u0a99 for on-hold\0"
        check = lambda mem: d["service_history"](mem, 837, name, b"on-hold", b"")
        for cut in (1, 4, 9, 12):
            mem = bytearray(65536)
            head = record(10534, start)[:30+cut]
            mem[16384-len(head):16384] = head
            mem[1024:1024+30+len(text)] = record(10535, text)
            tail = start[cut:] + record(10537, bound)
            mem[32768:32768+len(tail)] = tail
            events = check(mem)
            self.assertEqual(events, [(10534, 1405, 10099, b"on-hold", b""),
                                      (10537, 1405, None, None, None)])
            for i in (1024+8, 1024+30+text.index(b"99"), 16383, 32768, 32768+len(start)-cut-1):
                bad = bytearray(mem)
                bad[i] ^= 1
                self.assertEqual(check(bad), events[1:])
            mem[49152:49152+len(tail)] = tail
            self.assertEqual(check(mem), events[1:])

    def test_split_result_header_needs_the_exact_daemon_neighbors(self):
        header = vm["ui"]["decoder"]["HEADER"].pack
        path = next(iter(pre["locations"]()))
        odex = (pre["OAT"] + pre["encoded"](path) + ".odex").encode()
        info = (b"\x04artd\0GetBestInfo: odex next to the dex file (" + odex +
                b") is kOatUpToDate with filter 'verify' executable 'false'\0")
        skip = b"\x04artd\0Should not recompile\0"
        result = (b"\x04ArtService\0Dexopt result: DexContainerFileDexoptResult{dexContainerFile="
                  + path.encode() + b", primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, "
                  b"status=SKIPPED, dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, other=0}\0")
        prev = (header(1082, 962, 967, 4488, 100, 100, len(info)) + info
                + header(1082, 962, 967, 4489, 100, 200, len(skip)) + skip)
        head = header(1000, 841, 957, 4490, 100, 300, len(result))
        after = header(1082, 962, 984, 4491, 100, 400, len(info)) + info
        parse = vm["split_result_headers"]
        for cut in (12, 13, 20):
            mem = bytearray(65536)
            left, right = prev + head[:cut], head[cut:] + result + after
            start = 16384-len(left)
            mem[start:16384] = left
            mem[32768:32768+len(right)] = right
            self.assertEqual(list(parse(mem, 841)), [(1000, 841, 4490, 4, result[12:-1])])
            self.assertFalse(list(parse(mem, 842)))
            expected = (1000, 841, 4490, 4, result[12:-1])
            self.assertIn(expected, vm["observe_art"](bytes(mem), 841)[2])
            self.assertNotIn(expected, vm["observe_art"](bytes(mem), 842)[2])
            for p in (start+4, start+30+len(info)+8, start+90, 16384-cut+4,
                      32768, 32768+len(head)-cut+len(result)+12):
                bad = bytearray(mem)
                bad[p] ^= 128
                self.assertFalse(list(parse(bad, 841)), p)
            mem[-len(left):] = left
            self.assertFalse(list(parse(mem, 841)))
            self.assertNotIn(expected, vm["observe_art"](bytes(mem), 841)[2])

    def test_split_daemon_tag_and_payload_need_one_same_thread_followup(self):
        header = vm["ui"]["decoder"]["HEADER"]
        msg = (b"GetBestInfo: odex next to the dex file (/system/framework/oat/arm64/app.odex) "
               b"is kOatUpToDate with filter 'verify' executable 'false'")
        first = b"\x04artd\0" + msg + b"\0"
        second = b"\x04artd\0Should not recompile\0"
        head = header.pack(1082, 966, 975, 5042, 12, 428291703, len(first))
        follow = header.pack(1082, 966, 975, 5043, 12, 428492777, len(second))
        previous = (vm["RESULT_PREFIX"] + b"[packageName = com.android.keychain] "
                    b"DexContainerFileDexoptResult{dexContainerFile=/system/app/keychain.apk}\0")
        prior = header.pack(1000, 839, 958, 5041, 12, 425291703, len(previous)) + previous
        for cut in (4, 7, 13, 19):
            buf = bytearray(65536)
            buf[16384-cut-len(prior):16384] = prior + head[:cut]
            fragment = head[cut:] + first + follow + second
            buf[32768:32768+len(fragment)] = fragment
            self.assertEqual(list(vm["split_artd"](buf, 839)), [(1082, 966, 5042, 4, msg)])
            self.assertFalse(list(vm["split_artd"](buf, 840)))
            self.assertFalse(list(vm["split_artd"](buf)))
            for index in (0, 4, 12, 20, 28, 30, len(prior)-1, len(prior)):
                bad = bytearray(buf)
                bad[16384-cut-len(prior)+index] ^= 1
                self.assertFalse(list(vm["split_artd"](bad, 839)))
            buf[-cut-len(prior):] = prior + head[:cut]
            self.assertFalse(list(vm["split_artd"](buf, 839)))
        for cut in (20, 25, 29):
            buf = bytearray(65536)
            buf[16384-cut:16384] = head[:cut]
            fragment = head[cut:] + first + follow + second
            buf[32768:32768+len(fragment)] = fragment
            self.assertEqual(list(vm["split_artd"](buf)), [(1082, 966, 5042, 4, msg)])
            for pos in (16384-cut+4, 16384-cut+12, 32768+len(fragment)-3):
                bad = bytearray(buf)
                bad[pos] ^= 1
                self.assertFalse(list(vm["split_artd"](bad)))
            buf[-cut:] = head[:cut]
            self.assertFalse(list(vm["split_artd"](buf)))
        for cut in (1, 4, 6, 23, len(first)-13, len(first)-1):
            buf = bytearray(65536)
            buf[16384-cut-len(head):16384] = head + first[:cut]
            fragment = first[cut:] + follow + second
            buf[32768:32768+len(fragment)] = fragment
            self.assertEqual(list(vm["split_artd"](buf)), [(1082, 966, 5042, 4, msg)])
            self.assertIn((1082, 966, 5042, 4, msg), list(vm["artd_entries"](buf)))
            for index in (0, 4, 8, 12, 20, 28, 32):
                pos = 32768 + len(first) - cut + index
                buf[pos] ^= 1
                self.assertEqual(list(vm["split_artd"](buf)), [])
                buf[pos] ^= 1
            buf[49152:49152+len(fragment)] = fragment
            self.assertEqual(list(vm["split_artd"](buf)), [])

    def test_two_daemon_threads_need_both_skip_records(self):
        header = vm["ui"]["decoder"]["HEADER"]
        body = (b"\x04artd\0GetBestInfo: odex next to the dex file (/system/app/app.odex) "
                b"is kOatUpToDate with filter 'verify' executable 'false'\0")
        skip = b"\x04artd\0Should not recompile\0"
        def log(tid, seq, msg):
            return header.pack(1082, 957, tid, seq, 100, seq*5000, len(msg)) + msg
        head = log(963, 5354, body) + log(975, 5355, body)[:14]
        tail = log(975, 5355, body)[14:] + log(975, 5356, skip) + log(963, 5357, skip)
        mem = bytearray(65536)
        mem[16384-len(head):16384] = head
        mem[32768:32768+len(tail)] = tail
        self.assertEqual(list(vm["split_artd"](mem)), [(1082, 957, 5355, 4, body[6:-1])])
        for i in (16384-len(head)+8, 16384-len(head)+12, 16384-2, 32768+len(tail)-3,
                  32768+len(tail)-len(skip)-header.size+12):
            changed = bytearray(mem)
            changed[i] ^= 1
            self.assertFalse(list(vm["split_artd"](changed)))

    def test_interleaved_artd_threads_require_a_unique_complete_chain(self):
        header = vm["ui"]["decoder"]["HEADER"]

        def entry(tid, seq, msg, uid=1082, pid=959):
            return header.pack(uid, pid, tid, seq, 34, seq*1000, len(msg)) + msg

        prior = entry(980, 5597, vm["DEX_TIME"] + b"7.2ms " + b"x"*68 + b"\0", pid=980)
        body = (b"\x04artd\0GetBestInfo: odex next to the dex file (/system/framework/oat/arm64/app.odex) "
                b"is kOatUpToDate with filter 'verify' executable 'false'\0")
        head = prior + entry(967, 5598, body)[:-35]
        skip = b"\x04artd\0Should not recompile\0"
        other = entry(963, 5599, vm["DEX_EXIT"]) + entry(964, 5600, body) + entry(964, 5601, skip)
        tail = body[-35:] + other + entry(967, 5602, skip)
        data = bytearray(65536)
        data[16384-len(head):16384] = head
        data[32768:32768+len(tail)] = tail
        self.assertIn((1082, 959, 5598, 4, body[6:-1]), list(vm["split_artd"](data, 838)))
        for i in (16384-len(head), 32768+35+4, 32768+35+12, 32768+35+len(other)+8,
                  32768+35+len(other)+12, 32768+len(tail)-3):
            bad = bytearray(data)
            bad[i] ^= 1
            self.assertFalse(list(vm["split_artd"](bad, 838)))
        data[49152:49152+len(tail)] = tail
        self.assertFalse(list(vm["split_artd"](data, 838)))

    def test_preopt_bundle_rejects_missing_extra_and_corrupt_files(self):
        names = [pre["encoded"](p) + ext for p in pre["locations"]() for ext in (".odex", ".vdex")]
        for contents in (names[:-1], names + ["../bad"], names):
            with zipfile.ZipFile(io.BytesIO(), "w") as z:
                for name in contents:
                    z.writestr(name, b"substituted")
                with self.assertRaisesRegex(ValueError, "Wrong preopt content" if contents == names
                                            else "Unexpected preopt bundle"):
                    pre["checked_files"](z)

    def test_result_split_requires_the_following_artd_log(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: verify, status=SKIPPED\0"
        after = (b"\x04artd\0GetBestInfo: odex next to the dex file (/system/framework/oat/arm64/"
                 b"apex@com.android.healthfitness@priv-app@HealthConnectController.apk@classes.odex)\0")
        fields = (1000, 836, 952, 4701, 1798142391, 240816388, len(first))
        second = header.pack(1082, 958, 961, 4702, 1798142391, 242854222, len(after))
        buf = bytearray(65536)
        offset = 16384-len(first)+10
        buf[offset:16384] = first[:-10]
        suffix = first[-10:] + second + after
        buf[32768:32768+len(suffix)] = suffix
        self.assertEqual(vm["art_continuation"](buf, offset, fields), first)
        buf[49152:49152+len(suffix)] = suffix
        self.assertIsNone(vm["art_continuation"](buf, offset, fields))
        buf[32778] ^= 1
        buf[49162+12] ^= 1
        self.assertIsNone(vm["art_continuation"](buf, offset, fields))

    def test_result_split_between_odex_and_skip_needs_one_daemon_worker(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = (b"\x04artd\0GetBestInfo: odex next to the dex file (/system/priv-app/Test.odex) "
                 b"is kOatUpToDate with filter 'verify' executable 'false'\0")
        result = vm["RESULT_PREFIX"] + b"[packageName = com.android.networkstack.tethering] test\0"
        last = vm["ART_SKIP"]
        fields = (1000, 837, 957, 5047, 1798142391, 444616481, len(result))
        prev = (1082, 959, 967, 5046, 1798142391, 444415592, len(first))
        following = (1082, 959, 967, 5048, 1798142391, 444627647, len(last))
        start = 16384-len(result)+14
        before = start-2*header.size-len(first)
        buf = bytearray(65536)
        buf[before:16384] = header.pack(*prev) + first + header.pack(*fields) + result[:-14]
        tail = result[-14:] + header.pack(*following) + last
        buf[32768:32768+len(tail)] = tail
        join = vm["art_continuation"]
        self.assertEqual(join(buf, start, fields), result)
        for pos in (before, before+4, before+8, before+12, before+header.size,
                    start-header.size-3, 32768+14+8, 32768+14+header.size+7):
            damaged = bytearray(buf)
            damaged[pos] ^= 1
            self.assertIsNone(join(damaged, start, fields))
        buf[49152:49152+len(tail)] = tail
        self.assertIsNone(join(buf, start, fields))

    def test_result_split_between_consecutive_system_server_workers(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: [packageName = com.android.photopicker] test\0"
        after = (b"\x04ArtService\0Dexopt result: [packageName = com.android.dreams.basic] "
                 b"DexContainerFileDexoptResult{dexContainerFile=/system/app/Dreams.apk, "
                 b"primaryAbi=true, abi=arm64-v8a, status=SKIPPED}\0")
        fields = (1000, 835, 955, 4831, 1798142391, 456949573, len(first))
        buf = bytearray(65536)
        offset = 16384-51
        buf[offset:16384] = first[:51]
        for user, process, order, data, valid in (
                (1000, 835, 4832, after, True), (1000, 836, 4832, after, False),
                (1000, 835, 4833, after, False), (1082, 835, 4832, after, False),
                (1000, 835, 4832, after.replace(b"arm64", b"other"), False)):
            suffix = first[51:] + header.pack(user, process, 953, order, 1798142391,
                                              457077647, len(data)) + data
            buf[32768:32768+len(suffix)] = suffix
            self.assertEqual(vm["art_continuation"](buf, offset, fields), first if valid else None)

    def test_resource_only_neighbor_is_not_an_accepted_artifact(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: verify, status=SKIPPED\0"
        after = (b"\x04artd\0GetBestInfo: /apex/com.android.permission/priv-app/"
                 b"SafetyCenterResources@BP2A.250605.031.A2/"
                 b"SafetyCenterResources.apk has no usable artifacts\0")
        fields = (1000, 837, 956, 5384, 12, 341224240, len(first))
        second = header.pack(1082, 959, 966, 5385, 12, 344180833, len(after))
        buf = bytearray(65536)
        offset = 16384-len(first)+10
        buf[offset:16384] = first[:-10]
        suffix = first[-10:] + second + after
        buf[32768:32768+len(suffix)] = suffix
        self.assertEqual(vm["art_continuation"](buf, offset, fields), first)
        with self.assertRaisesRegex(ValueError, "Incomplete ARM64 preopt evidence"):
            vm["accepted"](837, [(1082, 959, 5385, 4, after[6:-1])], [])
        buf[32768+len(suffix)-4] ^= 1
        self.assertIsNone(vm["art_continuation"](buf, offset, fields))

    def test_interleaved_compilation_needs_both_neighbors(self):
        header = vm["ui"]["decoder"]["HEADER"]
        first = b"\x04ArtService\0Dexopt result: verify, status=SKIPPED\0"
        fields = (1000, 833, 949, 5849, 12, 650173629, len(first))
        timing = (b"\x04dex2oat64\0dex2oat took 170.100ms (54.727ms cpu) (threads: 2) "
                  b"arena alloc=0B (0B) java alloc=32KB (32768B)\0")
        status = b"\x04artd\0dex2oat returned code 0\0"
        prefix = header.pack(1082, 975, 975, 5850, 12, 661798536, len(timing)) + timing
        follow = header.pack(1082, 955, 963, 5851, 12, 664771518, len(status)) + status
        buf = bytearray(65536)
        offset = 16384-len(first)+10
        buf[offset:16384] = first[:-10]
        suffix = first[-10:] + prefix + follow
        buf[32768:32768+len(suffix)] = suffix
        self.assertEqual(vm["art_continuation"](buf, offset, fields), first)
        for index in (0, 12, 20, len(follow)-2):
            pos = 32778+len(prefix)+index
            buf[pos] ^= 1
            self.assertIsNone(vm["art_continuation"](buf, offset, fields))
            buf[pos] ^= 1

    def test_split_service_tag_needs_exact_prefix_and_unique_successor(self):
        header = vm["ui"]["decoder"]["HEADER"]
        body = b"Dexopt result: [packageName = com.android.providers.media.module] status=SKIPPED"
        payload = b"\x04ArtService\0" + body + b"\0"
        fields = (1000, 834, 955, 4727, 1798142391, 658493536, len(payload))
        timing = (b"\x04dex2oat64\0dex2oat took 175.827ms (50.005ms cpu) (threads: 2) "
                  b"arena alloc=0B (0B) java alloc=32KB (32768B)\0")
        status = b"\x04artd\0dex2oat returned code 0\0"
        first = header.pack(1082, 978, 978, 4728, 1798142391, 658649166, len(timing)) + timing
        second = header.pack(1082, 957, 961, 4729, 1798142391, 659000001, len(status)) + status
        scan = vm["split_result_prefixes"]
        for cut in (1, 7, 11, 19, len(vm["RESULT_PREFIX"])-1):
            buf = bytearray(65536)
            before = header.pack(*fields)+payload[:cut]
            after = payload[cut:] + first + second
            buf[16384-len(before):16384] = before
            buf[32768:32768+len(after)] = after
            self.assertEqual(list(scan(buf, 834)), [(1000, 834, 4727, 4, body)])
            self.assertFalse(list(scan(buf, 835)))
            for pos in (32768, 32768+len(after)-2):
                buf[pos] ^= 1
                self.assertFalse(list(scan(buf, 834)))
                buf[pos] ^= 1
            buf[49152:49152+len(after)] = after
            self.assertFalse(list(scan(buf, 834)))

    def test_art_result_between_timing_and_daemon_exit(self):
        header = vm["ui"]["decoder"]["HEADER"]
        timing = vm["DEX_TIME"] + b"196.198ms (52.640ms cpu) (threads: 2) arena alloc=0B (0B) java alloc=32KB\0"
        status = vm["DEX_EXIT"]
        message = b"Dexopt result: [packageName = com.android.ondevicepersonalization.services] status=SKIPPED"
        payload = b"\x04ArtService\0" + message + b"\0"
        stamp = 1798142391
        previous = header.pack(1082, 985, 985, 5509, stamp, 646546129, len(timing)) + timing
        result = header.pack(1000, 842, 961, 5510, stamp, 647004592, len(payload))
        following = header.pack(1082, 964, 969, 5511, stamp, 652943499, len(status)) + status
        buf = bytearray(65536)
        head = previous + result + payload[:8]
        tail = payload[8:] + following
        start = 16384 - len(head)
        buf[start:16384] = head
        buf[32768:32768+len(tail)] = tail
        scan = vm["split_result_prefixes"]
        self.assertEqual(list(scan(buf, 842)), [(1000, 842, 5510, 4, message)])
        for index in (start, start+4, start+12, start+20, start+28, start+31,
                      start+len(previous)-1, 32768+len(tail)-2):
            buf[index] ^= 1
            self.assertFalse(list(scan(buf, 842)))
            buf[index] ^= 1

    def test_preserves_kernel_recovery_and_board(self):
        old, new = export["startup"]["inventory"](), export["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({n for n in new if new[n] != old[n]}, {
            "pair/system.img", "pair/vendor.img", "trial/initrd", "trial/SHA256SUMS", "trial/images.sha256"})
        self.assertEqual(export["STAGE"], "j72t-android-stage-8d94cb5d-694312eb")
        self.assertEqual(export["startup"]["SYSTEM"], pre["SYSTEM"])
        for name in ("system", "vendor"):
            key = "pair/" + name + ".img"
            self.assertEqual(old[key][0], new[key][0])

    def test_sensor_trigger_only_changes_known_service(self):
        source = (b"service vendor.sensors-hal-j72s /vendor/bin/hw/android.hardware.sensors-service.j72s\r\n"
                  b"    class hal\r\n    user system\r\n    group system\r\n"
                  b"    interface aidl android.hardware.sensors.ISensors/default\r\n")
        result = export["earlier"](source)
        self.assertEqual(result, source + b"\non early-fs\n    start vendor.sensors-hal-j72s\n")
        for other in (result, source.replace(b"user system", b"user root"), b""):
            with self.assertRaises(ValueError):
                export["earlier"](other)

    def test_class_loaders_and_guest_names(self):
        paths = pre["locations"]()
        self.assertEqual(len(paths), 18)
        self.assertEqual(len({pre["encoded"](p) for p in paths}), 18)
        for loc, context in paths.items():
            self.assertEqual(pre["encoded"](loc), loc[1:].replace("/", "@") + "@classes")
            if loc.endswith("PermissionController.apk"):
                self.assertLess(context.index("extensions"), context.index("legacy"))
            if loc.endswith("DeviceLockController.apk"):
                self.assertGreater(context.index("extensions"), context.index("legacy"))
        with self.assertRaises(ValueError):
            pre["encoded"]("/apex/other.apk")

    def sample_pairs(self):
        daemons, results = [], []
        for i, path in enumerate(pre["locations"]()):
            name = pre["OAT"] + pre["encoded"](path) + ".odex"
            daemons.append((1082, 960, 100+i, 4, (
                f"GetBestInfo: odex next to the dex file ({name}) is kOatUpToDate "
                "with filter 'verify' executable 'false'").encode()))
            results.append((1000, 836, 200+i, 4, (
                "Dexopt result: DexContainerFileDexoptResult{dexContainerFile=" + path +
                ", primaryAbi=true, abi=arm64-v8a, actualCompilerFilter=verify, status=SKIPPED, "
                "dex2oatWallTimeMillis=0, dex2oatCpuTimeMillis=0, sizeBytes=0}").encode()))
        return daemons, results

    def test_split_first_daemon_header_requires_registration_workers_and_exact_results(self):
        header = vm["ui"]["decoder"]["HEADER"]
        def entry(pid, tid, seq, body):
            uid = 1000 if pid == 836 else 1082
            return header.pack(uid, pid, tid, seq, 10, seq*1000, len(body)) + body
        daemon = (entry(959, 959, 11, b"\x04artd\0Starting artd\0")
                  + entry(959, 959, 12, b"\x04AidlLazyServiceRegistrar\0Registering service artd\0")
                  + entry(959, 959, 13, b"\x04AidlLazyServiceRegistrar\0Process has 1 (of 1 available) "
                                          b"client(s) in use after notification artd has clients: 1\0")
                  + entry(836, 955, 14, b"\x04RolesPersistenceImpl\0roles.xml not found\0"))
        records, results = self.sample_pairs()
        verdict = [b"\x04artd\0" + r[-1] + b"\0" for r in records[:2]]
        result = [b"\x04ArtService\0" + r[-1] + b"\0" for r in results[:2]]
        extra = b"\x04artd\0GetBestInfo: odex next to the dex file (/system/priv-app/Test/oat/arm64/Test.odex)"
        other = vm["RESULT_PREFIX"] + b"{dexContainerFile=/system/priv-app/Test/Test.apk, primaryAbi=true}\0"
        first = entry(959, 966, 16, verdict[0])
        head = daemon + first[:6]
        tail = (first[6:] + entry(959, 969, 17, verdict[1])
                + entry(959, 964, 18, extra + b" is kOatUpToDate with filter 'verify' executable 'false'\0")
                + entry(959, 964, 19, vm["ART_SKIP"]) + entry(959, 969, 20, vm["ART_SKIP"])
                + entry(836, 954, 21, result[1]) + entry(959, 966, 22, vm["ART_SKIP"])
                + entry(836, 955, 23, other) + entry(836, 957, 24, result[0]))
        mem = bytearray(65536)
        mem[16384-len(head):16384] = head
        mem[32768:32768+len(tail)] = tail
        check = vm["first_daemon_verdict"]
        self.assertEqual(list(check(mem, 836)), [(1082, 959, 16, 4, records[0][-1])])
        self.assertFalse(list(check(mem, 838)))
        for pos in (16384-len(head), 16384-8, 16384-2, 32768, 32768+2, 32768+6,
                    32768+tail.index(vm["ART_SKIP"]), 32768+tail.rindex(b"/apex/")):
            bad = bytearray(mem)
            bad[pos] ^= 1
            self.assertFalse(list(check(bad, 836)))
        mem[49152:49152+len(tail)] = tail
        self.assertFalse(list(check(mem, 836)))

    def test_split_art_exact_copies_and_actual_conflicts(self):
        entries = vm["artd_entries"]
        row = self.sample_pairs()[0][0]
        def decode(other):
            with patch.dict(entries.__globals__, split_artd=lambda *_: iter([row, other])):
                return list(entries(b"", 836))
        self.assertEqual(decode(row), [row])
        for bad in ((*row[:4], row[-1]+b"x"), (*row[:3], 5, row[-1])):
            with self.assertRaisesRegex(ValueError, "Conflicting split ART"):
                decode(bad)

    def test_early_art_requires_full_sample_and_two_shared_records(self):
        retain = vm["retain_complete_art"]
        d, r = self.sample_pairs()
        first = (836, set(d), set(r))
        second = (836, set(d[1:]), set(r[:-1]))
        self.assertEqual(retain(first, second), first)
        self.assertIs(retain((836, set(d), set(r[1:])), second), second)
        for bad in ((837, set(d), set(r)), (836, set(), set(r)), (836, set(d), set()),
                    (836, {d[0], (*d[1][:4], b"conflict")}, set(r)),
                    (836, set(d), {r[0], (*r[1][:4], r[1][-1].replace(b"SKIPPED", b"FAILED"))})):
            with self.assertRaises(ValueError):
                retain(first, bad)

    def test_live_startup_matched_to_intact_compressed_page(self):
        daemons, results = self.sample_pairs()
        live = (836, set(daemons), set(results))
        header = vm["ui"]["decoder"]["HEADER"]
        def record(row, tag):
            uid, pid, seq, level, msg = row
            payload = bytes([level])+tag+b"\0"+msg+b"\0"
            return header.pack(uid, pid, pid, seq, 500, seq*1000, len(payload))+payload
        def page(a, r):
            return (b"".join(record(row,b"artd") for row in a) +
                    b"".join(record(row,b"ArtService") for row in r)).ljust(vm["PAGE"], b"\0")
        check = vm["compressed_anchors"]
        a, r = daemons[:2], results[:2]
        valid = page(a,r)
        self.assertEqual(check(836, live, [valid,valid]), (set(a),set(r)))
        for pages in ([], [page(a,[]),page([],r)], [valid[:-1]], [page(a,r[:1])],
                      [valid,page([],results[2:3]).replace(b"SKIPPED",b"FAILURE")],
                      [valid,valid.replace(b"SKIPPED",b"FAILURE")]):
            with self.assertRaises(ValueError):
                check(836, live, pages)
        with self.assertRaises(ValueError):
            check(836, (836,set(daemons[:-1]),set(results)), [valid])
        with self.assertRaises(ValueError):
            check(838, live, [valid])

    def test_requires_every_accepted_pair_and_a_corresponding_skip(self):
        daemons, results = self.sample_pairs()
        check = vm["accepted"]
        self.assertEqual(check(836, daemons, results), 18)
        for key, bad in enumerate((1083, 962, 500, 5, b"wrong")):
            with self.assertRaises(ValueError):
                check(836, [(*daemons[0][:key], bad, *daemons[0][key+1:]), *daemons[1:]], results)
        for a, b in ((daemons[1:], results), (daemons, results[:-1]),
                     (daemons, [*results, (*results[0][:4], results[0][-1].replace(b"SKIPPED", b"FAILED"))]),
                     (daemons + [(1082, 960, 166, 4, b"Running dex2oat: --zip-location=/apex/foo")], results)):
            with self.assertRaises(ValueError):
                check(836, a, b)

    def test_requires_early_registration_in_the_sensor_domain(self):
        events = [
            b"processing action (early-fs) from (/vendor/etc/init/android.hardware.sensors-service.j72s.rc:7)",
            b"started service 'vendor.sensors-hal-j72s' has pid 504",
            b"starting service 'zygote'...",
            b"servicemanager: Caller(pid=504,uid=1000,sid=u:r:hal_sensors_j72s:s0) "
            b"Found android.hardware.sensors.ISensors/default in device VINTF manifest.",
            b"servicemanager: Caller(pid=838,uid=1000,sid=u:r:system_server:s0) "
            b"Found android.hardware.sensors.ISensors/default in device VINTF manifest."]
        check = vm["registration"]
        self.assertEqual(check(b"\0".join(events), 838), 504)
        for bad in (events[1:], events[:-1], [*events, events[1]], events[:3]+events[3:][::-1],
                    events + [b"Since 'android.hardware.sensors.ISensors/default' could not be found"]):
            with self.assertRaises(ValueError):
                check(b"\0".join(bad), 838)


if __name__ == "__main__":
    unittest.main()
