"""Evidence checks for the H4 VM audio path."""
from pathlib import Path
import runpy
import tempfile
import unittest

pcm = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))
prefix = b"\xff\xff?J72VM ALSA "
ready = prefix + b"stereo ready\0"
setup = [prefix + b"control=%d value=%d uid=1041 pid=690 end\0" % (i, int(i > 0)) for i in range(3)]
started = prefix + b"playback rate=48000 channels=2 uid=1041 pid=690 end\0"
app = (2000, 2049, 12000, 4, b"speaker frames=24000 rate=48000 channels=2")
service = (1000, 921, 11000, 3, b"audio")
closed = (1041, 690, 12100, 3, b"teardownIo: closing PCM devices")


class VendorCandidate(unittest.TestCase):
    def setUp(self):
        self.codec = runpy.run_path(str(Path(__file__).with_name("h4-codec-candidate.py")))

    def test_selector_is_the_only_property_change(self):
        end = b"# end of file\n"
        prefix = b"ro.config.low_ram=true\n"
        self.assertEqual(self.codec["select"](prefix + end),
                         prefix + b"media.c2.hal.selection=aidl\n" + end)
        for bad in (prefix, b"media.c2.hal.selection=hidl\n" + end,
                    b"media.c2.hal.selection=aidl\n" + end):
            with self.assertRaises(ValueError):
                self.codec["select"](bad)

    def test_existing_output_and_untrusted_source_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, dst = Path(tmp) / "input", Path(tmp) / "output"
            with src.open("wb") as data:
                data.truncate(128 << 20)
            dst.write_bytes(b"keep")
            with self.assertRaises(ValueError):
                self.codec["build"](src, dst)
            self.assertEqual(dst.read_bytes(), b"keep")
            with self.assertRaises(ValueError):
                self.codec["stage"](src)
            self.assertEqual(src.stat().st_mode & 0o200, 0o200)
            symlink = Path(tmp) / "link"
            symlink.symlink_to(src)
            with self.assertRaises(ValueError):
                self.codec["stage"](symlink)


class GraphicsAllocation(unittest.TestCase):
    def test_windows_require_each_pixel_format_and_the_same_probe(self):
        check = pcm["layer_windows"]
        key = (2000, 1241)
        messages = [b"begin windows", b"RGBA8 64x32 pixels=2 queued=1 SwiftShader",
                    b"RGB10_A2 64x32 pixels=2 queued=1 SwiftShader",
                    b"FP16 64x32 pixels=2 queued=1 SwiftShader", b"windows released"]
        rows = [(*key, 970+i, 4, msg) for i, msg in enumerate(messages)]
        check(rows[::-1] + rows, key)
        for i in range(len(rows)):
            with self.assertRaises(ValueError):
                check(rows[:i] + rows[i+1:], key)
        for replacement in [(2000, 1242, 972, 4, messages[2]), (*key, 972, 6, messages[2]),
                            (*key, 972, 4, messages[2].replace(b"pixels=2", b"pixels=0")),
                            (*key, 971, 4, messages[2]), (*key, 972, 4, messages[1])]:
            with self.assertRaises(ValueError):
                check(rows[:2] + [replacement] + rows[3:], key)
        with self.assertRaises(ValueError):
            check(rows + [(*key, 975, 6, b"crash")], key)

    def test_h4_optional_formats_distinguish_queries_from_allocations(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-gralloc.py")))
        empty = {tag: [] for tag in audit["CLIENTS"]}
        probe = (1000, 600, 100, 4, b"J72Alloc unsupported 59 1x1")
        second = (1000, 600, 103, 4, b"J72Alloc unsupported 60 320x240")
        def parse(records):
            return audit["classify"](records, empty)
        check = audit["validate_queries"]
        report = parse([probe, second, probe])
        check(report)
        self.assertEqual(report["format_calls"]["RGBA_10101010"]["unsupported"], {"1x1": 1})
        self.assertEqual(report["format_calls"]["YCBCR_P210"]["unsupported"], {"320x240": 1})
        with self.assertRaises(ValueError):
            check(parse([probe]))
        for method in (b"allocate", b"allocate2"):
            request = (1000, 600, 110, 4, b"J72Alloc " + method + b" 59 1x1")
            recorded = parse([probe, second, request])
            self.assertEqual(recorded["format_calls"]["RGBA_10101010"][method.decode()], {"1x1": 1})
            with self.assertRaises(ValueError):
                check(recorded)
        for wrong in ((1000, 600, 109, 4, b"J72Alloc unsupported 59"),
                      (1000, 600, 109, 4, b"J72Alloc unsupported 61 1x1"),
                      (1000, 600, 100, 4, second[-1]),
                      (1000, 600, 109, 6, probe[-1]),
                      (1000, 600, 109, 6, audit["PREFIX"] + b"0x3c")):
            with self.assertRaises(ValueError):
                check(parse([probe, second, wrong]))
        errors = {**empty, b"GraphicBufferAllocator": [(1000, 601, 105, 6, b"Failed to allocate")]}
        with self.assertRaises(ValueError):
            check(audit["classify"]([probe, second], errors))

    def test_service_rejections_do_not_substitute_for_client_failures(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-gralloc.py")))
        prefix = audit["PREFIX"]
        rgb = (1000, 600, 50, 6, prefix + b"0x3b")
        yuv = (1000, 600, 52, 6, prefix + b"0x3c")
        partial = (1000, 600, 54, 6, prefix + b"0x3b\x00bad")
        failed = (1000, 600, 56, 6, b"Failed to allocate. Unsupported combination")
        rows = {tag: [] for tag in audit["CLIENTS"]}
        check = audit["classify"]
        initial = check([rgb, yuv, rgb, partial], rows)
        self.assertEqual(initial["unsupported_descriptors"], {"RGBA_10101010": 1, "YCBCR_P210": 1})
        self.assertEqual(initial["unknown_or_incomplete_format"], 1)
        self.assertEqual(sum(initial["retained_client_errors"].values()), 0)
        client = (1046, 746, 59, 6, b"fetchGraphicBlock for Output failed with status 14")
        rows[b"C2SoftHevcDec"] = [client, client]
        later = check([failed, rgb], rows)
        self.assertEqual(later["retained_client_errors"]["C2SoftHevcDec"], 1)
        self.assertEqual(later["other_service_warnings_or_errors"], 1)
        for invalid in ([], [rgb, (1000, 601, *yuv[2:])]):
            with self.assertRaises(ValueError):
                check(invalid, rows)
        with self.assertRaises(ValueError):
            audit["reader"]["inspect"](Path("/tmp"), audit["audit"])


class ProcessGroups(unittest.TestCase):
    def test_deduplicate_and_separate_generic_failures(self):
        check = runpy.run_path(str(Path(__file__).with_name("audit-h4-scheduling.py")))["summarize"]
        error = (833, 4263, 6, b"AddTidToCgroup failed to write '737'; path=foreground; process: Permission denied")
        second = (487, 4265, 6, error[-1].replace(b"foreground", b"").replace(b"process:", b"task:"))
        summary = (833, 4264, 6, b"Failed to add task into cgroup")
        damage = (833, 4266, 6, error[-1][:-6])
        report = check(833, [error, error, second, summary, damage])
        self.assertEqual(report["denied_writes"], 2)
        self.assertEqual(report["targets"], 1)
        self.assertEqual(report["denied_by_path"], {"process:foreground": 1, "task:/": 1})
        self.assertEqual(report["denied_by_writer"], {"system_server": 1, "other": 1})
        self.assertEqual(report["generic_failure_messages"], 1)
        self.assertEqual(report["other_or_incomplete_errors"], 1)
        with self.assertRaises(ValueError):
            check(833, [error, (*error[:3], b"conflict")])


class VolumeStartup(unittest.TestCase):
    @staticmethod
    def engine_fixture():
        volume = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
        rows = [(1000, 812, 5300 + i, 4,
                 b"updateIndexFactors() stream:%d index min/max:%d/%d indexStepFactor:%.1f" %
                 (i, lo, hi, 3.5 if i == 0 else 1.0)) for i, (lo, hi) in volume["RANGES"].items()]
        config = (1041, 652, 903, 3, b"getEngineConfig: number of strategies parsed: 0, "
                  b"default strategy: -1, number of volume groups parsed: 15")
        return volume, rows, config

    def test_engine_groups_require_hal_and_all_correct_factors(self):
        volume, rows, config = self.engine_fixture()
        check = volume["check"]
        got = check(812, 16000, rows, [], [], groups=[config])
        self.assertEqual((got["engine_seq"], got["streams"]), (903, 11))
        from unittest.mock import patch
        live = {b"AHAL_Config": [config], b"AS.AudioService": rows, b"J72PCM": [app]}
        with patch.dict(volume["audit"].__globals__, service=lambda _: (812, 100),
                        entries=lambda _, tag: live.get(tag, [])):
            early = volume["snapshot"](None)
            del live[b"AHAL_Config"]
            self.assertEqual(volume["audit"](None, groups=True, early=early)["engine_seq"], 903)
            with self.assertRaises(ValueError):
                volume["audit"](None, groups=True)
            live[b"AHAL_Config"] = [(*config[:2], 905, *config[3:])]
            with self.assertRaises(ValueError):
                volume["audit"](None, groups=True, early=early)
        error = (1041, 670, 1200, 6, b"invalid volume index range in the curve:")
        for missing in ([], [(1000, *config[1:])], [(*config[:2], 5315, *config[3:])],
                        [(*config[:4], config[4].replace(b"15", b"14"))],
                        [config, (*config[:4], b"getEngineConfig: No audio configuration files found")]):
            with self.assertRaises(ValueError):
                check(812, 16000, rows, [], [], groups=missing)
        with self.assertRaises(ValueError):
            check(812, 16000, rows, [error], [], groups=[config])
        rows[0] = (*rows[0][:4], rows[0][4].replace(b"3.5", b"1.0"))
        with self.assertRaises(ValueError):
            check(812, 16000, rows, [], [], groups=[config])

    def test_engine_audit_distinguishes_missing_evidence_from_bad_curves(self):
        volume, rows, config = self.engine_fixture()
        bad = (1041, 670, 1200, 6, b"invalid volume index range in the curve:")
        late = (*bad[:2], 6000, *bad[3:])
        other = (*config[:2], 905, *config[3:])
        for groups, policy, counts in [([], [], (0, 0, 0)), ([config, other], [], (2, 0, 0)),
                                       ([config], [bad, bad, late], (1, 1, 1)), ([], [late], (0, 0, 1))]:
            n, early, later = counts
            with self.subTest(counts=counts), self.assertRaisesRegex(
                    ValueError, f"distinct HAL configs={n}, invalid curves before ranges={early}, "
                                f"during or after={later}"):
                volume["check"](812, 16000, rows, policy, [], groups=groups)

    def test_explicit_groups_preserve_points_and_internal_fallback(self):
        from xml.etree import ElementTree as ET
        module = runpy.run_path(str(Path(__file__).with_name("h4-volume-groups.py")))
        curves = ET.Element("volumes")
        refs = ET.fromstring("<volumes><reference name='flat'><point>0,-600</point>"
                             "<point>100,0</point></reference></volumes>")
        for stream in module["LIMITS"]:
            for n in range(5):
                ET.SubElement(curves, "volume", stream="AUDIO_STREAM_" + stream,
                              deviceCategory=str(n), ref="flat")
        groups = ET.fromstring(module["compose"](curves, refs)).findall("volumeGroups/volumeGroup")
        self.assertEqual(len(groups), 15)
        self.assertEqual(groups[0].findtext("indexMax"), "5")
        self.assertEqual(groups[-1].findtext("name"), "AUDIO_STREAM_CALL_ASSISTANT")
        for group in groups:
            self.assertEqual(len(group.findall("volume")), 5)
            for row in group.findall("volume"):
                self.assertEqual([p.text for p in row], ["0,-600", "100,0"])
        curves.remove(curves[0])
        with self.assertRaises(ValueError):
            module["compose"](curves, refs)
        with self.assertRaises(ValueError):
            module["build"](lambda path: b"" if path == module["TARGET"] else b"wrong")

    def test_ranges_precede_playback_with_early_and_late_errors_preserved(self):
        volume = runpy.run_path(str(Path(__file__).with_name("audit-h4-volume.py")))
        rows = [(1000, 812, 5300 + i, 4,
                 b"updateIndexFactors() stream:%d index min/max:%d/%d indexStepFactor:1.0" % (i, lo, hi))
                for i, (lo, hi) in volume["RANGES"].items()]
        error = (1041, 670, 1200, 6, b"invalid volume index range in the curve:")
        move = (1041, 670, 5482, 5, b"moveEffects() bad srcIo 0")
        result = volume["check"](812, 16000, rows + rows, [error], [move])
        self.assertEqual(result["streams"], 11)
        self.assertEqual(result["invalid_curve_before_ranges"], 1)
        self.assertEqual(result["move_effects_during_or_after"], 1)
        for invalid in (rows[:-1], rows + [(1000, 812, 5330, 6, b"Failed initStreamVolume with status=-1")],
                        rows + [(1000, 812, 5332, *rows[0][3:])],
                        [(1000, 812, 16001, *rows[0][3:])] + rows[1:],
                        [(1000, 812, 5300, 4, rows[0][-1].replace(b"1/15", b"1/5"))] + rows[1:]):
            with self.assertRaises(ValueError):
                volume["check"](812, 16000, invalid, [], [])
        with self.assertRaises(ValueError):
            volume["inspect"](Path("/tmp"))


class SilentPcm(unittest.TestCase):
    def test_presentation(self):
        first = dict(request_ms=57660, start_ms=57743, complete_ms=58291, advanced=49152)
        extra = [dict(request_ms=64319, start_ms=63730, complete_ms=65576, advanced=122880),
                 dict(request_ms=72580, start_ms=72663, complete_ms=74766, advanced=151552)]
        markers = [[57743, 3, "123", 3032, 12032, 21032],
                   [63730, 3, "456", 42896, 60896, 78896],
                   [72663, 3, "789", 12032, 48032, 84032]]
        events = []
        ends = []
        for i, (track, frames, head, at_head) in enumerate(zip(
                [first, *extra], (24000, 48000, 96000), (58065, 65300, 74439), (12288, 36864, 81920))):
            msg = (f"frames={frames} request={track['request_ms']} head={head} atHead={at_head} "
                   f"complete={track['complete_ms']} presented={frames} age=0")
            events.append((2000, 2126, i*100+1, 4, msg.encode()))
            ends.append((2000, 2126, i*100+2, 4, b"end"))
        def parse(rows):
            return pcm["presentation_records"](rows, ends[:1], ends[1:])
        samples = parse(events)
        def check(data):
            return pcm["presentation"](first, extra, markers, data)
        self.assertEqual(check(samples)[0]["at_head"], 12288)
        for row in ((2000, 2127, 1, 4, events[0][4]), (2000, 2126, 3, 4, events[0][4]),
                    (2000, 2126, 1, 4, b"invalid")):
            with self.assertRaises(ValueError):
                parse([row, *events[1:]])
        with self.assertRaises(ValueError):
            parse(events[1:])
        for field, value in (("at_head", 24001), ("presented", 23999), ("age_ms", 100),
                             ("request_ms", 57661), ("head_ms", 58292), ("head_ms", True)):
            with self.assertRaises(ValueError):
                check([{**samples[0], field: value}, *samples[1:]])
        # Trial 361. The API returned all frames before enough time
        # had elapsed from the measured start of the second interval.
        short = dict(extra[0], start_ms=64423, request_ms=64259, complete_ms=65416)
        short_stamp = dict(samples[1], request_ms=64259, head_ms=65166, at_head=33792,
                           complete_ms=65416, age_ms=0)
        def replay(sample):
            return pcm["presentation"](first, [short, extra[1]],
                                       [markers[0], [64423, 3, "456", 6032, 24032, 42032], markers[2]],
                                       [samples[0], sample, samples[2]])
        with self.assertRaisesRegex(ValueError, "Early presentation for 48000 frames at 993 ms"):
            replay(short_stamp)
        short["complete_ms"] = short_stamp["complete_ms"] = 65423
        self.assertEqual(replay(short_stamp)[1]["presented"], 48000)
        first["advanced"] = 23999
        with self.assertRaises(ValueError):
            check(samples)

    def test_active_marker_noise_margin(self):
        # The paired 48 kHz tap decoded at a peak of 5866 in signed 16-bit
        # samples. Exercise both extremes against a half-level marker.
        import re
        patch = Path(__file__).with_name("h4-pcm-active.patch").read_text()
        levels = re.findall(r"^\+ +data\[index \+ [13]\] = .*? \? (-?\d+) : (\d+)\);$", patch, re.M)
        self.assertEqual(len(levels), 2)
        for block in range(128):
            for word, pair in zip((0x27db91ae, 0x6b43af00 | block), levels):
                for noise in (-5866, 5866):
                    decoded = 0
                    for bit in reversed(range(32)):
                        high = int(pair[(word >> bit) & 1])
                        self.assertTrue(-128 <= high <= 127)
                        sample = high * 128 + noise
                        self.assertGreaterEqual(abs(sample), 8)
                        decoded = decoded*2 + (sample > 0)
                    self.assertEqual(decoded, word)

    def test_paired_presentation_records(self):
        pair = pcm["paired_presentations"]
        primary = [(2000, 2152, 10 * i, 4, bytes([i])) for i in (1, 2, 3)]
        backup = [(uid, pid, seq + 1, level, msg) for uid, pid, seq, level, msg in primary]
        self.assertEqual(pair(primary, backup), set(primary))
        self.assertEqual(pair(primary[1:], backup), set(backup))
        self.assertEqual(pair(primary, backup[1:]), set(primary))
        for bad in (backup[:1], [*backup[1:], (2000, 2152, 11, 4, b"wrong")],
                    [*backup[1:], (2000, 2152, 12, 4, backup[1][4])],
                    [*backup[1:], (2000, 2152, 9, 4, backup[0][4])],
                    [*backup[1:], (2000, 2153, 11, 4, backup[0][4])]):
            with self.assertRaises(ValueError):
                pair(primary, bad)
        with self.assertRaises(ValueError):
            pair(primary[:2], backup[1:])

    def test_marker_latency_diagnostic(self):
        diagnose = runpy.run_path(str(Path(__file__).with_name("diagnose-h4-pcm.py")))["diagnose"]
        drivers, markers, stamps, ends = [], [], [], []
        for i, n in enumerate((24000, 48000, 96000)):
            req = 50000 + i * 10000
            start = req - 800 if i == 1 else req + 100
            offset = 48000 if i == 1 else 0
            end = req + n // 48 + (250 if i == 1 else 150)
            drivers.append((689, start, start + 3000, 120000, 115200))
            markers.append((689, start, 3, ("123", "456", "789")[i],
                            *(offset + n * k // 8 + 32 for k in (1, 4, 7))))
            msg = (f"frames={n} request={req} head={end-200} atHead={n-4000} "
                   f"complete={end} presented={n} age=10")
            stamps.append((2000, 2100, 2*i+1, 4, msg.encode()))
            msg = f"request={req} complete={end}"
            if i:
                msg += f" frames={n} rate=48000 channels=2"
            ends.append((2000, 2100, 2*i+2, 4, msg.encode()))
        log = "\n".join("VM PCM " + k + " " + repr(v) for k, v in (
            ("driver records", drivers), ("stereo records", markers),
            ("presentation samples", stamps), ("clock records", ends[:1]),
            ("repeat records", ends[1:])))
        actual = diagnose(log)
        self.assertFalse(actual["timing_errors"])
        active = actual["tracks"][1]
        self.assertEqual(active["driver_start_offset_ms"], -800)
        self.assertEqual(active["estimated_first_frame_ms"], 200)
        self.assertEqual(active["presentation_minus_estimated_tail_ms"], 40)
        self.assertTrue(diagnose(log.replace("61250", "61630"))["timing_errors"])
        for bad in (log + "\n" + log, log.replace("456", "123"),
                    log.replace("61250", "61630", 1), log.replace("driver records", "missing")):
            with self.assertRaises(ValueError):
                diagnose(bad)

    def test_stream_buffered_tail_uses_card_timestamp(self):
        # Run 344 reached the playback head 302 ms before presentation.
        previous = dict(stop_ms=75000, complete_ms=74390)
        data = dict(start_ms=80541, stop_ms=114077, request_ms=80458, complete_ms=112280,
                    queued=1609728, advanced=1609728, blocks=128, errors=0, first=6032,
                    last=1530032, frames=1536000, underruns=0, final=1, at_head=1521664,
                    drained_ms=112582, presented=1536000, age_ms=0)
        self.assertEqual(pcm["continuity"](previous, data), data)
        with self.assertRaisesRegex(ValueError, "markers 127/128, sequence or spacing errors 7"):
            pcm["continuity"](previous, {**data, "blocks": 127, "errors": 7})
        # Run 345 presented every frame but still failed the independent head limit.
        with self.assertRaisesRegex(ValueError, "playback head 31767 ms .*presentation 32092 ms"):
            pcm["continuity"](previous, {**data, "request_ms": 80464, "complete_ms": 112231,
                                         "drained_ms": 112556, "at_head": 1519616})
        with self.assertRaisesRegex(ValueError, "driver overlap 31739 ms"):
            pcm["continuity"](previous, {**data, "stop_ms": 112280})
        for field, value in (("drained_ms", 112280), ("age_ms", 44), ("stop_ms", 112280),
                             ("complete_ms", 112257), ("underruns", 1), ("presented", 1521664)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                pcm["continuity"](previous, {**data, field: value})

    def test_refill_timing(self):
        raw = (b"\xff\xff?J72VM refill pid=688 start=80100 count=374 gap=110004 at=5240000 "
               b"min=3004 when=16000210 tail=220000 endnd\n")
        rows = pcm["refill_evidence"](raw)
        self.assertFalse(pcm["refill_evidence"](raw[:-1]))
        self.assertFalse(pcm["refill_evidence"](raw[3:]))
        self.assertEqual(pcm["refill_evidence"](raw[:-3] + b"\0"), rows)
        stream = dict(start_ms=80100, stop_ms=112186, queued=1540096)
        dma = dict(buffer=16384, primed=8192, period=1024)
        read = pcm["refill_interval"]
        timing = read(rows, 688, stream, dma)
        self.assertEqual(timing["min_lead_frames"], 3004)
        self.assertEqual(timing["longest_gap_us"], 110004)
        for bad in (set(), rows | pcm["refill_evidence"](raw.replace(b"=374", b"=375"))):
            with self.assertRaises(ValueError):
                read(bad, 688, stream, dma)
        with self.assertRaises(ValueError):
            read(rows, 689, stream, dma)
        for key, val in (("start_ms", 80101), ("longest_gap_us", 60000), ("gap_end_us", 1000),
                         ("min_lead_at_us", 32000000), ("min_lead_frames", -1024), ("refills", 20),
                         ("stop_gap_us", -1), ("refills", True), ("unknown", 9)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                pcm["refill_timing"](stream, dma, {**timing, key: val})

    def test_dma_runtime_binding(self):
        raw = b"\xff\xff?J72VM dma pid=688 start=80100 buffer=12288 period=2048 threshold=6144 primed=8192 endnd\n"
        rows = pcm["dma_evidence"](raw)
        self.assertEqual(rows, {(688, 80100, 12288, 2048, 6144, 8192)})
        self.assertFalse(pcm["dma_evidence"](raw[3:]))
        self.assertFalse(pcm["dma_evidence"](raw[:-1]))
        self.assertEqual(pcm["dma_evidence"](raw[:-3] + b"\0"), rows)
        stream = dict(start_ms=80100, queued=1540096, advanced=1536000)
        read = pcm["dma_interval"]
        data = read(rows, 688, stream)
        self.assertEqual(data["buffer"], 12288)
        fine = {(688, 80100, 16384, 1024, 8192, 8192)}
        self.assertEqual(read(fine, 688, stream, fine=True)["period"], 1024)
        reserve = {(688, 80100, 20480, 1024, 10240, 12288)}
        self.assertEqual(read(reserve, 688, stream, fine=True, reserve=True)["primed"], 12288)
        for small, deep in ((True, False), (False, True)):
            with self.assertRaises(ValueError):
                read(reserve, 688, stream, fine=small, reserve=deep)
        with self.assertRaises(ValueError):
            read(fine, 688, stream, fine=True, reserve=True)
        with self.assertRaises(ValueError):
            read(fine, 688, stream)
        with self.assertRaises(ValueError):
            read(rows, 688, stream, fine=True)
        for records in (set(), rows | {(689, 80100, 12288, 2048, 6144, 8192)}):
            with self.assertRaises(ValueError):
                read(records, 688, stream)
        with self.assertRaises(ValueError):
            read(rows, 689, stream)
        for key, val in (("start_ms", 80101), ("buffer", 16384), ("period", 4096), ("threshold", 8192),
                         ("primed", 4096), ("primed", 8192.0), ("unknown", 1)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                pcm["dma_geometry"](stream, {**data, key: val})
        for key, val in (("advanced", 1536001), ("queued", 1535999), ("queued", 1548289)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                read(rows, 688, {**stream, key: val})

    def test_sync_record(self):
        kernel = (b"\xff\xff?J72VM sync pid=683 start=84588 state=4 xrun=1 "
                  b"late=1 peak_ns=21333335 endnd\n")
        evidence = pcm["sync_evidence"](kernel)
        read = pcm["sync_record"]
        stream = {"start_ms": 84588}
        self.assertTrue(read(evidence, stream, 683)["xrun"])
        self.assertFalse(pcm["sync_evidence"](kernel[3:]))
        for bad in ([], list(evidence)*2, [(684, 84588, 4, 1, 1, 21333335)],
                    [(683, 84589, 4, 1, 1, 21333335)], [(683, 84588, 4, 0, 1, 21333335)],
                    [(683, 84588, 1, 0, 1, 21333334)]):
            with self.assertRaises(ValueError):
                read(bad, stream, 683)

    def test_continuous_stream(self):
        kernel = b"\xff\xff?J72VM stream pid=688 start=80100 n=128 errors=0 first=6032 last=1530032 endnd\n"
        stamps = pcm["stream_evidence"](kernel)
        self.assertEqual(stamps, {(688, 80100, 128, 0, 6032, 1530032)})
        self.assertFalse(pcm["stream_evidence"](kernel[3:]))
        prior = [(2000, 2128, 16925, 4, b"previous")]
        tap = [(2000, 2128, 18000, 4, b"tap")]
        previous = dict(stop_ms=75022, complete_ms=73929)
        events = [(2000, 2128, 17500, 4,
                   b"request=80100 complete=112110 frames=1536000 underruns=0 final=1 "
                   b"atHead=1520000 drained=112160 presented=1536000 age=2")]
        counters = [(688, 80100, 112200, 1540096, 1540096)]
        def read(rows=counters, marks=stamps, records=events):
            return pcm["streamed"](rows, 688, prior, records, tap, marks, previous)
        data = read()
        self.assertEqual(data["blocks"], 128)
        self.assertEqual(data["drained_ms"] - data["complete_ms"], 50)
        with self.assertRaises(ValueError):
            read(records=[(*events[0][:4], events[0][4].split(b" atHead=")[0])])
        with self.assertRaises(ValueError):
            # The last marker is visible but its trailing samples are missing.
            pcm["continuity"](previous, {**data, "first": 10128, "last": 1534128, "advanced": 1536000})
        with self.assertRaisesRegex(ValueError, "one marked virtual PCM interval, found 2"):
            read(marks={*stamps, (688, 85100, 1, 0, 6032, 6032)})
        split = [(688, 84588, 99350, 708608, 708608), (688, 99472, 119430, 970752, 957440)]
        marks = {(688, 84588, 59, 0, 6032, 702032), (688, 99472, 69, 69, 5424, 821424)}
        with self.assertRaisesRegex(ValueError, r"gap 122 ms, queued minus advanced 0 frames, "
                                                r"markers 59\+69, AudioTrack underruns 0"):
            read(rows=split, marks=marks)
        with self.assertRaisesRegex(ValueError, "found 2$"):
            read(rows=split + split[:1], marks=marks)
        three = [(688, 84067, 86713, 126976, 126976), (688, 86901, 87328, 20480, 20480),
                 (688, 87592, 119000, 1527808, 1527808)]
        blocks = {(688, 84067, 11, 0, 6032, 126032), (688, 86901, 1, 1, 11056, 11056),
                  (688, 87592, 116, 116, 2576, 1382576)}
        with self.assertRaisesRegex(ValueError, r"gap 188 ms.*gap 264 ms.*markers 11\+1\+116"):
            read(rows=three, marks=blocks)
        for broken in (three[1:], three + three[1:2], [*three[:1], (688,86901,88000,20480,20480), three[2]]):
            with self.assertRaisesRegex(ValueError, "interval, found 3$"):
                read(rows=broken, marks=blocks)
        for bad in (set(), {(687, 80100, 128, 0, 6032, 1530032)}):
            with self.assertRaises(ValueError):
                read(marks=bad)
        for bad in ([], [*counters, (688, 80100, 81000, 34000, 34000)], [(689, *counters[0][1:])]):
            with self.assertRaises(ValueError):
                read(rows=bad)
        for bad in ([], [(2000, 2129, *events[0][2:])], [(2000, 2128, 18001, *events[0][3:])]):
            with self.assertRaises(ValueError):
                read(records=bad)
        for field, value in (("start_ms", 74000), ("complete_ms", 111000), ("underruns", 1),
                             ("frames", 1535999), ("first", 6033), ("errors", 1), ("final", 2),
                             ("drained_ms", 112100), ("drained_ms", 112620), ("age_ms", 90),
                             ("at_head", 1536001), ("presented", 1535999),
                             ("blocks", 127), ("advanced", 1535999), ("queued", 100), ("last", False)):
            with self.assertRaises(ValueError):
                pcm["continuity"](previous, {**data, field: value})

    def test_stereo_marker_positions_and_provenance(self):
        parse = pcm["marker_evidence"]
        read = pcm["stereo"]
        record = b"J72VM marks pid=680 start=57020 hits=3 ids=123 offsets=3032,12032,21032 end"
        self.assertEqual(parse(b"\xff\xff?" + record + b"nd\n"),
                         {(680, 57020, 3, "123", 3032, 12032, 21032)})
        self.assertFalse(parse(record + b"\0"))
        self.assertFalse(parse(b"\xff\xff?" + record[:-2]))
        first = dict(start_ms=57020, advanced=24576)
        extra = [dict(start_ms=63747, advanced=81920), dict(start_ms=71844, advanced=151552)]
        marks = [[57020, 3, "123", 3032, 12032, 21032],
                 [63747, 3, "456", 7168, 25168, 43168],
                 [71844, 3, "789", 13000, 49000, 85000]]
        self.assertEqual(read(first, extra, marks), marks)
        with self.assertRaisesRegex(ValueError, "rewind or jump beyond the ring in interval 78431"):
            read(first, extra, [*marks, [78431, 4, "0", 0, 0, 0]])
        for index, value in enumerate([57021, 2, "321", 3031, 12033, 21033]):
            bad = [*marks[0]]
            bad[index] = value
            with self.assertRaises(ValueError):
                read(first, extra, [bad, *marks[1:]])
        for invalid in (marks[:2], marks[::-1], [*marks, marks[2]],
                        [[57020, 3, "123", 7000, 16000, 25000], *marks[1:]],
                        [[57020, 3, "123", 20, 9020, 18020], *marks[1:]]):
            with self.assertRaises(ValueError):
                read(first, extra, invalid)

    def test_repeats_require_three_separate_timed_playbacks(self):
        read = pcm["repeated"]
        first = pcm["interval"](start_ms=61000, stop_ms=61512, request_ms=60990,
                                complete_ms=61450, queued=24576, advanced=24576)
        tap = (2000, 2049, 12400, 4, b"SoundPool decoded Effect_Tick.ogg")
        second = (2000, 2049, 12100, 4, b"request=67500 complete=68500 frames=48000 rate=48000 channels=2")
        third = (2000, 2049, 12200, 4, b"request=75520 complete=77520 frames=96000 rate=48000 channels=2")
        rows = [(690, 67510, 68534, 49152, 49152), (690, 75525, 77573, 98304, 98304)]
        records = read(rows, 690, [app], [third, second, second], [tap], first)
        self.assertEqual([r["frames"] for r in records], [48000, 96000])
        with self.assertRaisesRegex(ValueError, "48000 frames took 1630 ms, expected 900..1500 ms"):
            pcm["series"](first, [dict(records[0], complete_ms=69130), records[1]])
        for bad in ([], [second], [third], [(2000, 2050, *second[2:]), third],
                    [second, (*third[:2], 12401, *third[3:])],
                    [second, (*third[:4], third[4].replace(b"48000", b"44100"))],
                    [second, (*third[:4], third[4].replace(b"77520", b"76400"))],
                    [second, (*third[:4], third[4].replace(b"75520", b"75499"))]):
            with self.assertRaises(ValueError):
                read(rows, 690, [app], bad, [tap], first)
        for bad in (rows[:1], [(691, *rows[0][1:]), rows[1]],
                    [*rows, (690, 67600, 68500, 48000, 41000)],
                    [(690, 67510, 68534, 49152, 47999), rows[1]],
                    [rows[0], (690, 75525, 77573, 98304, 95999)],
                    [rows[0], (690, 74000, 77200, 144000, 143000)]):
            with self.assertRaises(ValueError):
                read(bad, 690, [app], [second, third], [tap], first)

    def test_driver_counters_follow_the_exact_probe(self):
        parse = pcm["counter_evidence"]
        read = pcm["measured"]
        valid = b"J72VM PCM pid=690 start=61000 stop=63300 queued=110592 advanced=106496 end"
        row = (690, 61000, 63300, 110592, 106496)
        self.assertEqual(parse(b"\xff\xff?" + valid + b"\0"), {row})
        self.assertEqual(parse(b"\xff\xff?" + valid + b"nd\n\x04\xf3\xff"), {row})
        self.assertFalse(parse(b"\xff\xff?" + valid + b"nd"))
        self.assertFalse(parse(b"init: " + valid + b"\0"))
        self.assertFalse(parse(b"\xff\xff?" + valid + b"0\0"))
        clock = (2000, 2049, 11999, 4, b"request=60990 complete=61600")
        self.assertEqual(read([row], 690, [app], [clock])["advanced"], 106496)
        for bad in ([], [row, (690, 61100, 63400, 100000, 90000)],
                    [(691, *row[1:])], [(690, 31000, 33000, 88000, 86000)],
                    [(*row[:3], 23000, 23000)], [(*row[:3], 25000, 26000)],
                    [(*row[:3], 220000, 210000)], [(690, 61500, *row[2:])]):
            with self.assertRaises(ValueError):
                read(bad, 690, [app], [clock])
        for bad in ([], [(2000, 2050, *clock[2:])], [(*clock[:2], 13000, *clock[3:])],
                    [(*clock[:4], b"request=61000 complete=61001")]):
            with self.assertRaises(ValueError):
                read([row], 690, [app], bad)

    def test_vorbis_profile_requires_matching_config_and_no_service_error(self):
        check = pcm["picture_profile"]
        tap = (2000, 2049, 12090, 4, b"SoundPool decoded Effect_Tick.ogg")
        allocation = (2000, 2049, 12003, 4,
                      b"Created component [c2.android.vorbis.decoder] for [c2.android.vorbis.decoder]")
        bound = (2000, 2049, 12014, 3,
                 b"[c2.android.vorbis.decoder] buffers are bound to CCodec for this session")
        self.assertEqual(check([app], [tap], [bound, allocation, bound], []), 0)
        issue = (1000, 921, 8000, 6, b"Media Quality Service not found.")
        video = (1000, 921, 7980, 4, allocation[4].replace(b"vorbis", b"hevc"))
        ready = (1000, 921, 8001, 3, bound[4].replace(b"vorbis", b"hevc"))
        def verify_video(*rows):
            return check([app], [tap], [allocation, bound, *rows], [issue])
        self.assertEqual(verify_video(video, ready), 1)
        for bad in ([video], [ready], [video, (1000, 920, *ready[2:])],
                    [video, (1000, 921, 8002, *ready[3:])],
                    [video, (1000, 921, 7999, *allocation[3:]), ready]):
            with self.assertRaisesRegex(ValueError, "lookup error"):
                verify_video(*bad)
        for invalid in ([bound], [allocation], [allocation, (2000, 2048, *bound[2:])],
                        [allocation, (2000, 2049, 12002, *bound[3:])],
                        [allocation, (2000, 2049, 12093, *bound[3:])]):
            with self.assertRaises(ValueError):
                check([app], [tap], invalid, [])
        with self.assertRaisesRegex(ValueError, "lookup error"):
            check([app], [tap], [allocation, bound], [(1000, 921, 8000, 6, b"Media Quality Service not found.")])
        with self.assertRaises(ValueError):
            check([app], [(2000, 2050, *tap[2:])], [allocation, bound], [])

    def test_media_profile_report_needs_both_markers_and_playback(self):
        from unittest.mock import patch
        check = runpy.run_path(str(Path(__file__).with_name("report-j72t-vm.py")))["media_profile"]
        stage = "VM MediaCodec audio profile library verified\n"
        count = "VM MediaCodec HEVC missing picture service 1\n"
        ok = count + "VM MediaCodec Vorbis profile check passed\n"
        self.assertIsNone(check(""))
        with self.assertRaises(ValueError):
            check(stage + ok)
        with patch.dict(check.__globals__, startup_wake=lambda text: True,
                        silent_pcm=lambda text: {"decoded_effect": "Effect_Tick.ogg"}):
            self.assertIn("Vorbis", check(stage + ok))
            self.assertEqual(check(stage + ok)["hevc_missing_picture_service"], 1)
            for bad in (ok, stage, stage + ok + ok, ok + stage, stage + ok.replace(count, ""),
                        stage + ok.replace("1", "-1")):
                with self.assertRaises(ValueError):
                    check(bad)

    def test_resource_failure_matches_unknown_process_tags(self):
        header = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))["HEADER"]
        reason = b"Failed to query component interface for required system resources: 6"
        def record(name, level=6, seq=400):
            data = bytes([level]) + name + b"\0" + reason + b"\0"
            return header.pack(10093, 1541, 1542, seq, 12, 340, len(data)) + data
        def scan(data):
            return list(pcm["resource_failures"](data, header))
        for tag in (b"FuseDaemon", b"mediaserver", b"android.process.media", b"other"):
            sample = record(tag)
            self.assertEqual(scan(sample), [(10093, 1541, 400, 6, reason)])
            self.assertFalse(scan(sample[:-1]))
            self.assertFalse(scan(record(tag, level=3)))
            self.assertFalse(scan(record(tag, seq=0)))
        self.assertFalse(scan(b"\0" + reason + b"\0"))

    def test_hevc_check_requires_buffer_mode_and_no_lookup_errors(self):
        check = pcm["video_check"]
        made = (10093, 1544, 100, 4, b"Created component [c2.android.hevc.decoder] for [c2.android.hevc.decoder]")
        bound = (10093, 1544, 120, 3, b"[c2.android.hevc.decoder] buffers are bound to CCodec for this session")
        raw = (10093, 1544, 121, 3, b"Client requested ByteBuffer mode decoder w/o color format set: using default planar color format")
        decision = (10093, 1544, 140, 3, b"[c2.android.hevc.decoder#61] absent index=0x60010821 descriptors=35")
        rows = [made, bound, raw]
        self.assertEqual(check([decision], rows, [], 0), 35)
        for bad in ([made, bound], [bound, raw], [made, (10093, 1542, *bound[2:]), raw],
                    [made, bound, (10093, 1544, 99, *raw[3:])]):
            with self.assertRaises(ValueError):
                check([decision], bad, [], 0)
        for bad in ([], [(*decision[:4], decision[4].replace(b"0x60010821", b"0x5200081c"))],
                    [(*decision[:4], decision[4].replace(b"35", b"0"))]):
            with self.assertRaises(ValueError):
                check(bad, rows, [], 0)
        for errors, missing in (([service], 0), ([], 1)):
            with self.assertRaises(ValueError):
                check([decision], rows, errors, missing)

    def test_video_pixels_require_a_complete_same_process_decode(self):
        client = (2000, 1230, 805, 4, b'Available Codec2 services: "software"')
        def check(probe, decisions, codecs, logs=(client,)):
            return pcm["hevc_pixels"](probe, decisions, codecs, logs)
        start = (2000, 1230, 800, 4, b"begin software HEVC")
        end = (2000, 1230, 910, 4, b"HEVC frames=3 samples=18432 timestamps=3 eos=1 looper=exited")
        created = (2000, 1230, 810, 4, b"Created component [c2.android.hevc.decoder] for [c2.android.hevc.decoder]")
        bound = (2000, 1230, 820, 3, b"[c2.android.hevc.decoder] buffers are bound to CCodec for this session")
        cap = (2000, 1230, 850, 3, b"[c2.android.hevc.decoder#324] absent index=0x60010821 descriptors=35")
        self.assertEqual(check([end, start, end], [cap], [bound, created]), start[:2])
        failure = (2000, 1230, 915, 6, b"release -- transaction failed.")
        for invalid in ([], [client, failure], [client, (*failure[:3], 3, b"release -- call failed: 2.")],
                        [client, (*failure[:2], 905, *failure[3:])],
                        [(2000, 1231, *client[2:])], [(*client[:2], 918, *client[3:])]):
            with self.assertRaises(ValueError):
                check([start, end], [cap], [created, bound], invalid)
        old_end = (*end[:4], end[4].split(b" looper=")[0])
        with self.assertRaises(ValueError):
            check([start, old_end], [cap], [created, bound])
        other = (2000, 1231, *failure[2:])
        self.assertEqual(check([start, end], [cap], [created, bound], [client, other]), start[:2])
        for wrong in ([], [created], [(2000, 1037, *created[2:]), bound], [created, (*bound[:2], 880, *bound[3:])]):
            with self.assertRaises(ValueError):
                check([start, end], [cap], wrong)
        for wrong in ([start], [start, (2000, 1113, *end[2:])], [start, (*end[:4], end[4][:-1] + b"0")],
                      [start, end, (2000, 1230, 912, 6, b"launch-failed")]):
            with self.assertRaises(ValueError):
                check(wrong, [cap], [bound, created])
        for wrong in ([], [(2000, 1400, *cap[2:])], [(*cap[:2], 911, *cap[3:])]):
            with self.assertRaises(ValueError):
                check([start, end], wrong, [bound, created])

    def test_hevc_report_needs_cross_process_evidence(self):
        from unittest.mock import patch
        check = runpy.run_path(str(Path(__file__).with_name("report-j72t-vm.py")))["codec_capabilities"]
        start = "VM HEVC resource and surface policy verified\n"
        ready = "VM HEVC ByteBuffer verified descriptors=35\n"
        audio = ("VM Codec2 Vorbis capability library verified\n"
                 'VM Codec2 Vorbis decisions {"resources": 1, "usage": 1}\n')
        with patch.dict(check.__globals__, media_profile=lambda _: {"hevc_missing_picture_service": 0}):
            basic = check(audio + start + ready)
            self.assertEqual(basic["hevc_descriptors"], 35)
            self.assertNotIn("hevc_decode", basic)
            staged = "VM HEVC pixel probe staged\n"
            verified = "VM HEVC pixels verified\n"
            result = check(staged + audio + start + verified + ready)
            self.assertEqual(result["hevc_decode"], dict(frames=3, samples=18432, timestamps=3, eos=True))
            self.assertNotIn("hevc_looper_exited", result)
            fresh = "VM HEVC release probe staged\n"
            teardown = "VM HEVC pixels and looper exit verified\n"
            updated = check(fresh + audio + start + teardown + ready)
            self.assertTrue(updated["hevc_looper_exited"])
            self.assertEqual(updated["retained_probe_client_errors"], 0)
            for bad in (fresh + start + verified + ready, staged + start + teardown + ready,
                        fresh + start + ready, fresh + start + teardown + teardown + ready):
                with self.assertRaises(ValueError):
                    check(audio + bad)
            for bad in (staged + start + ready, start + verified + ready, staged + verified + start + ready):
                with self.assertRaises(ValueError):
                    check(audio + bad)
            for bad in (start, ready, ready + start, start + ready + ready, start + ready.replace("35", "0")):
                with self.assertRaises(ValueError):
                    check(audio + bad)
            with self.assertRaises(ValueError):
                check(start + ready)
        with patch.dict(check.__globals__, media_profile=lambda _: {"hevc_missing_picture_service": 1}):
            with self.assertRaises(ValueError):
                check(audio + start + ready)

    def test_codec_guard_requires_probe_and_both_indices(self):
        check = pcm["capability_check"]
        tap = (2000, 2049, 12090, 4, b"SoundPool decoded Effect_Tick.ogg")
        usage = (2000, 2049, 12042, 3, b"[c2.android.vorbis.decoder#6] absent index=0x5200081c descriptors=30")
        resources = (1000, 805, 8000, 3, b"[c2.android.vorbis.decoder#608] absent index=0x60010821 descriptors=30")
        def probe(rows, faults=(), server=()):
            return check([app], [tap], rows, faults, server)
        self.assertEqual(probe([usage, usage, resources]), dict(resources=1, usage=1))
        for bad in ([], [usage], [resources], [resources, (2000, 2011, *usage[2:])],
                    [resources, (*usage[:2], 12100, *usage[3:])],
                    [resources, (*usage[:4], usage[4].replace(b"30", b"0"))],
                    [resources, usage, (*usage[:2], 12045, *usage[3:])]):
            with self.assertRaises(ValueError):
                probe(bad)
        with self.assertRaisesRegex(ValueError, "interface"):
            probe([usage, resources], [(1046, 700, 12047, 6, b"We have a failed config")])
        with self.assertRaisesRegex(ValueError, "resource"):
            probe([usage, resources], server=[(1013, 733, 12029, 6, b"required system resources: 6")])

    def test_codec_report_requires_consistent_evidence(self):
        from unittest.mock import patch
        check = runpy.run_path(str(Path(__file__).with_name("report-j72t-vm.py")))["codec_capabilities"]
        stage = "VM Codec2 Vorbis capability library verified\n"
        trace = "VM Codec2 output usage diagnostic enabled\n"
        detail = 'VM Codec2 Vorbis decisions {"resources": 1, "usage": 12}\n'
        self.assertIsNone(check(""))
        with self.assertRaises(ValueError):
            check(stage + detail)
        with patch.dict(check.__globals__, media_profile=lambda _: True):
            self.assertEqual(check(trace), {"mode": "trace"})
            self.assertEqual(check(stage + detail)["unadvertised"]["usage"], 12)
            for bad in (stage, detail, detail + stage, stage + detail + detail, trace + detail,
                        stage + detail.replace("12", "0"), stage + detail.replace("12", "true")):
                with self.assertRaises(ValueError):
                    check(bad)

    def test_codec_build_rejects_unpaired_library(self):
        code = runpy.run_path(str(Path(__file__).with_name("h4-codec-usage.py")))
        for name, args in (("link", (bytes(910072), {})), ("trace", (bytes(910072),))):
            with self.assertRaises((ValueError, SystemExit)):
                code[name](*args)

    def test_media_library_rejects_other_images(self):
        media = runpy.run_path(str(Path(__file__).with_name("h4-media-profile.py")))
        with self.assertRaisesRegex(ValueError, "original H4"):
            media["link"](bytes(1024), bytes(8), bytes(16))

    def test_mixer_evidence(self):
        route = pcm["route"]
        self.assertEqual(route(ready + b"".join(setup)), 690)
        for bad in (b"".join(setup), ready + b"".join(setup[::-1]), ready + setup[0] + setup[2],
                    ready + setup[0] + setup[1] + setup[2].replace(b"690", b"691"),
                    ready + b"".join(setup).replace(b"value=0", b"value=1"),
                    ready + b"".join(setup).replace(b"1041", b"1000")):
            with self.assertRaises(ValueError):
                route(bad)

    def test_soundpool_requires_the_same_process_and_a_successful_load(self):
        check = pcm["decoded"]
        tap = (2000, 2049, 12090, 4, b"SoundPool decoded Effect_Tick.ogg")
        service = (1013, 702, 8000, 4, b'Available Codec2 services: "software"')
        check([app], [tap, tap], [], [], [service])
        for bad in ([], [tap, (*tap[:2], 12100, *tap[3:])], [(1000, *tap[1:])],
                    [(2000, 199, *tap[2:])], [(*tap[:2], app[2], *tap[3:])],
                    [(*tap[:3], 6, tap[4])], [(*tap[:4], b"decoded")]):
            with self.assertRaises(ValueError):
                check([app], bad, [], [], [service])
        failed = (1000, 921, 8392, 5, b"Error while loading samples")
        no_codec = (*service[:4], b"No Codec2 services declared in the manifest.")
        for errors, sound, stores in (([], [], []), ([], [], [service, no_codec]),
                                      ([failed], [], [service]), ([], [failed], [service])):
            with self.assertRaises(ValueError):
                check([app], [tap], errors, sound, stores)

    def test_position_warning_and_close_order(self):
        check = pcm["verify"]
        for when in (10001, app[2]):
            with self.assertRaisesRegex(ValueError, "close after playback"):
                check(True, [app], [service], [(*closed[:2], when, *closed[3:])], 690, 921, 9900)
        warning = (1041, 690, 11999, 5, b"refinePosition: no opened devices")
        with self.assertRaisesRegex(ValueError, "position queried"):
            check(True, [app], [service], [warning, closed], 690, 921, 9900)

    def test_kernel_start(self):
        running = pcm["started"]
        self.assertFalse(running(ready, 690))
        self.assertTrue(running(started, 690))
        for bad in (started * 2, started.replace(b"48000", b"44100"),
                    started.replace(b"pid=690", b"pid=702"), started.replace(b"channels=2", b"channels=1")):
            with self.assertRaises(ValueError):
                running(bad, 690)

    def test_playback_requires_android_and_alsa(self):
        check = pcm["verify"]
        check(True, [app, app], [service], [closed], 690, 921, 9900)
        for playback, probe, events in (
                (False, [app], [service]), (True, [], [service]), (True, [app], []),
                (True, [(1000, *app[1:])], [service]),
                (True, [(*app[:2], 98, *app[3:])], [service]),
                (True, [(*app[:4], b"launch-failed")], [service]),
                (True, [app], [service, (1013, 699, 12394, 6, b"failed")])):
            with self.assertRaises(ValueError):
                check(playback, probe, events, [closed], 690, 921, 9900)
        for rows in ([], [(1041, 699, *closed[2:])], [closed, (1041, 690, 12089, 5,
                     b"transfer: sink 0 incomplete data sent, dropping 4096 frames")]):
            with self.assertRaises(ValueError):
                check(True, [app], [service], rows, 690, 921, 9900)


if __name__ == "__main__":
    unittest.main()
