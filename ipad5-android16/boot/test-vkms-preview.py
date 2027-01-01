"""Synthetic scanout tests for the private portrait VM."""
from pathlib import Path
import runpy
import unittest
import subprocess
import zlib
import tempfile

code = runpy.run_path(str(Path(__file__).with_name("read-vkms-preview.py")))
sample = code["sample"]
header = code["HEADER"]


def frame(fmt=b"XR24", seq=2, fb=5, width=384):
    return (header.pack(seq, b"J72V", width, 512, fmt, fb, 1250000000)
            + b"\x10\x30\xab\x00" * (384 * 512))


class TestVMDriver(unittest.TestCase):
    def test_tour_retains_exact_frames_and_releases_input(self):
        from unittest.mock import Mock, patch
        import json
        tour = runpy.run_path(str(Path(__file__).with_name("record-h4-tour.py")))
        clock = Mock()
        clock.monotonic.side_effect = lambda: clock.now
        clock.now = 0
        def advance(seconds):
            clock.now += seconds
        clock.sleep.side_effect = advance
        command = Mock()
        moves = [("Scroll", 184, 392, 115, .16, 1)]
        with tempfile.TemporaryDirectory() as folder, patch.dict(tour["record"].__globals__,
                time=clock, TOUR=moves, command=command):
            dest = Path(folder)
            tour["record"](frame(), None, dest)
            data = json.loads((dest / "tour.json").read_text())
            self.assertEqual(data["frames"], [[0, 2]])
            self.assertEqual((dest / "2.rgb").read_bytes(), sample(frame())[-1])
            self.assertEqual(command.call_args_list[0].kwargs["events"][-1]["data"]["down"], True)
            self.assertEqual(command.call_args_list[-1].kwargs["events"][-1]["data"]["down"], False)
            self.assertEqual(data["events"][0][1][-1][1:], [184, 115])
            self.assertAlmostEqual(data["duration"], 2.7, delta=.01)

    def test_tour_rejects_broken_timeline_and_outside_touch(self):
        import json
        video = runpy.run_path(str(Path(__file__).with_name("render-h4-tour.py")))
        self.assertIn(r"\pos(83,71)", video["markers"]([("Tap", [[1, 50, 44]], 1.05)]))
        with self.assertRaises(ValueError):
            video["markers"]([("Tap", [[1, 390, 44]], 1.05)])
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for frames in ([], [[0, 2], [1, 2]], [[1, 2], [.9, 4]], [[0, 2], [3.5, 4]]):
                (root / "tour.json").write_text(json.dumps(dict(duration=3, frames=frames)))
                with self.assertRaises(ValueError):
                    video["render"](root, root / "out.mp4", False)

    def test_sf_worker_source_guard(self):
        driver = runpy.run_path(str(Path(__file__).with_name("build-h4-swiftshader.py")))
        generate, patch = driver["generate"], driver["sf_config"]
        fixture = "cfg.setWorkerThreadCount(threadCount);\ncfg.setWorkerThreadInitializer([](int) {\n});"
        for n in (1, 2):
            result = patch(fixture, n)
            self.assertIn(f"cfg.setWorkerThreadCount(compositor ? {n} : threadCount);", result)
            self.assertIn("config.threadCount == 0 && threadCount == 2", result)
            self.assertIn('std::strcmp(name, "surfaceflinger") == 0', result)
            self.assertEqual(result.count("J72tSFRender"), 1)
        for layout, count in ((fixture, 0), (fixture, 3), ("", 1), (fixture * 2, 1)):
            with self.assertRaises(ValueError):
                patch(layout, count)
        for option in ("short_spin", "fair_workers", "fast_codegen", "all_queues", "two_clusters"):
            with self.assertRaisesRegex(ValueError, "unmodified conversion profile"):
                generate(None, None, jit=1, sf_workers=1, swizzle=True, **{option: True})

    def test_trace_experiment_requires_disposable_input(self):
        stage = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))["vm_sf_trace_off"]
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "system.img"
            path.write_bytes(b"untouched")
            with self.assertRaisesRegex(ValueError, "private bound H4"):
                stage(path)
            self.assertEqual(path.read_bytes(), b"untouched")

    def test_trace_comparison_excludes_other_experiments(self):
        prepare = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))["prepare"]
        base = dict(settings_probe=True, retain_system=True, packaged=True, panel_props=True, home=True,
                    adbe=True, pacing="check", sf_trace="enabled")
        for extra in (dict(sf_trace="other"), dict(app_art="baseline"), dict(dual_driver="other"),
                      dict(fallback="other"), dict(pacing="trace")):
            with self.assertRaisesRegex(ValueError, "Unexpected H4 compositor probe"):
                prepare(None, None, None, **(base | extra))

    def test_refuses_unknown_hal(self):
        load = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))["load_dual_driver"]
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "unverified"
            path.write_bytes(b"not a driver")
            with self.assertRaisesRegex(ValueError, "Expected"):
                load(path)
            for size in (27109216, 27125600):
                with path.open("wb") as file:
                    file.truncate(size)
                with self.assertRaisesRegex(ValueError, "Wrong VM queue driver"):
                    load(path)
            link = path.with_suffix(".symlink")
            link.symlink_to(path)
            with self.assertRaisesRegex(ValueError, "Expected"):
                load(link)


class TestOverlap(unittest.TestCase):
    verify = b'/bin/verify-images /images.sha256\n'
    restore = (b'"$bb" mount -t tmpfs -o size=832m,nosuid,nodev,noexec tmpfs /volatile\n'
               b'"$bb" sh /restore-volatile "$bb" /templates /volatile\n')
    change = staticmethod(runpy.run_path(str(Path(__file__).with_name("stage-vm-data.py")))["overlap_checks"])

    def test_packaged_progress_preserved(self):
        mount, restore = self.restore.splitlines(True)
        traced = b"progress temporary-storage\n" + mount + b"progress restore-templates\n" + restore
        script = self.change(self.verify + b"progress image-mounts\n" + traced + b"progress attach-data\n")
        self.assertEqual(script.count(b"progress temporary-storage"), 1)
        self.assertEqual(script.count(b"progress restore-templates"), 1)
        self.assertLess(script.index(b"progress restore-templates"), script.index(b"restore_pid="))
        self.assertLess(script.index(b'wait "$restore_pid"'), script.index(b"progress image-mounts"))
        with self.assertRaises(ValueError):
            self.change(self.verify + traced.replace(b"restore-templates", b"unknown"))

    def test_requires_both_before_attachment(self):
        script = self.change(self.verify + self.restore + b'echo attached\n')
        script = script.replace(b'/bin/verify-images', b'verify')
        for mount, restore, verify in ((0, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0, 1), (0, 1, 1)):
            stub = (f'bb=fake\nfake() {{ if [ "$1" = mount ]; then return {mount}; fi; '
                    f'echo restored; return {restore}; }}\nverify() {{ return {verify}; }}\n')
            run = subprocess.run(["sh", "-ec", stub + script.decode()], capture_output=True)
            ok = not (mount or restore or verify)
            self.assertEqual(run.returncode == 0, ok)
            self.assertEqual(run.stdout, b'' if mount else b'restored\n' + (b'attached\n' if ok else b''))

    def test_bad_source(self):
        source = self.verify + self.restore
        for bad in (self.restore, self.verify, self.restore + self.verify,
                    self.verify + source, source + self.restore, self.change(source)):
            with self.assertRaises(ValueError):
                self.change(bad)


class TestFrame(unittest.TestCase):
    def test_navigation_region_is_independent(self):
        screen = runpy.run_path(str(Path(__file__).with_name("measure-vm-tap.py")))["screen"]
        raw = bytearray(frame())
        seq, body, nav = screen(raw, include_nav=True)
        self.assertEqual(len(nav), 384*28)
        raw[header.size + 498*1536 + 302*4 + 1] = 222
        self.assertEqual(screen(raw), (seq, body))
        self.assertNotEqual(screen(raw, include_nav=True)[2], nav)
        raw[0] = 3
        self.assertIsNone(screen(raw, include_nav=True))

    def test_response_samples(self):
        timing = runpy.run_path(str(Path(__file__).with_name("measure-vm-tap.py")))
        self.assertIsNone(timing["screen"](frame(seq=3)))
        n, grid = timing["screen"](frame())
        self.assertEqual((n, len(grid)), (2, 96 * 428))
        self.assertEqual(set(grid), {0x30})
        changes = [(.01, bytes(31) + grid[31:]), (.07, bytes(32) + grid[32:]),
                   (.18, bytes(1024) + grid[1024:])]
        row = timing["summarize"](12, 14, .06, 2, grid, changes, None)
        self.assertEqual((row["first_ms"], row["major_ms"], row["last_change_ms"]),
                         (70, 180, 180))
        self.assertEqual(row["changed_samples"], 1024)
        self.assertIsNone(timing["summarize"](1, 2, .06, 2, grid, [], None)["first_ms"])
        with self.assertRaises(ValueError):
            timing["measure"](None, None, 1, 2, 60, 2.2, 67)

    def test_swipe_trace_uses_two_clocks_and_wraps_sequence(self):
        timing = runpy.run_path(str(Path(__file__).with_name("measure-vm-tap.py")))
        sample = timing["screen"](frame(), include_nav=True, with_time=True)
        self.assertEqual(sample[-1], 1250000000)
        trace = timing["swipe_trace"]
        changes = [(.100, b"abc"), (.401, b"adc"), (.651, b"adc")]
        stamps = [(0xfffffffe, 9000000000), (2, 9300000000), (4, 9400000000)]
        rows = trace(changes, stamps, 0xfffffffc, 401)
        self.assertEqual([r["skipped"] for r in rows], [0, 1, 0])
        self.assertEqual([r["guest_gap_ms"] for r in rows], [None, 300, 100])
        self.assertEqual([r["host_gap_ms"] for r in rows], [None, 301, 250])
        self.assertEqual([r["different_samples"] for r in rows], [1, 0, 0])
        self.assertIsNone(trace(changes, stamps, 0xfffffffc, None)[0]["different_samples"])
        with self.assertRaises(ValueError):
            trace(changes, stamps[:1], 0xfffffffc, None)

    def test_stripe_detection(self):
        detect = code["striped_frame"]
        rgb = bytearray(384 * 512 * 3)
        for row in range(73, 440, 8):
            rgb[1152*row:1152*(row+1)] = bytes([212])*1152
            if row == 153:
                self.assertFalse(detect(rgb))
        self.assertTrue(detect(rgb))
        self.assertFalse(detect(bytes([244])*len(rgb)))
        with self.assertRaises(ValueError):
            detect(rgb[:-1])

    def test_preview_polls_only_new_committed_frames(self):
        from unittest.mock import Mock, patch
        poll = code["next_sample"]
        window = bytearray(frame(seq=2))
        clock = Mock()
        clock.monotonic.return_value = 0
        sequence = iter((2, 3, 4, 6))
        def advance(interval):
            self.assertEqual(interval, .004)
            clock.monotonic.return_value += interval
            window[:4] = next(sequence).to_bytes(4, "little")
        clock.sleep.side_effect = advance
        # A write racing the copy returns None. Wait for the next coherent image.
        reader = Mock(side_effect=[None, sample(frame(seq=6))])
        with patch.dict(poll.__globals__, time=clock, sample=reader):
            self.assertEqual(poll(window, 1, 1)[0], 3)
        self.assertEqual(reader.call_count, 2)
        self.assertEqual(clock.sleep.call_count, 4)

    def test_preview_deadline_on_unchanged_or_busy_plane(self):
        from unittest.mock import Mock, patch
        poll = code["next_sample"]
        for seq in (0, 2, 4, 5):
            clock = Mock()
            clock.monotonic.side_effect = [0, .004, .008]
            reader = Mock()
            with patch.dict(poll.__globals__, time=clock, sample=reader):
                with self.assertRaises(TimeoutError):
                    poll(frame(seq=seq), 2, .008)
            reader.assert_not_called()

    def test_wait_for_battery_after_launcher_before_swiping(self):
        from unittest.mock import Mock, patch
        check = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))["check"]
        vk = check.__globals__["vk"]
        snap = Mock(side_effect=[(n, 1, "AR24", 25, pixels) for n, pixels in
                                 enumerate((b"partial", b"wallpaper", b"complete"), 1)])
        icon = Mock()
        with tempfile.TemporaryDirectory() as work, \
             patch.dict("os.environ", {"J72T_VM_BOUND_TABLET": "1", "J72T_VM_POWER": "1"}, clear=True), \
             patch.dict(vk, snapshot=snap, png=lambda pixels: pixels,
                        launcher_sample=lambda fmt, pixels: pixels != b"partial"), \
             patch.dict(check.__globals__, check_power_icon=icon,
                        waiting_for_status=lambda name, pixels: pixels == b"wallpaper",
                        measure=Mock(side_effect=RuntimeError("first swipe"))):
            with self.assertRaisesRegex(RuntimeError, "first swipe"):
                check(None, Path(work), focus_delivered=True)
            self.assertEqual((Path(work) / "home.png").read_bytes(), b"complete")
        icon.assert_called_once_with("home", b"complete")
        self.assertEqual([call.kwargs.get("after") for call in snap.call_args_list], [None, 1, 2])
        self.assertEqual(snap.call_args_list[1].kwargs["deadline"], snap.call_args_list[2].kwargs["deadline"])

    def test_pixel_order(self):
        for fmt in (b"XR24", b"AR24", b"XB24", b"AB24"):
            n, fb, fourcc, uptime, rgb = sample(frame(fmt))
            self.assertEqual((n, fb, fourcc, uptime), (1, 5, fmt.decode(), 1.25))
            pixel = b"\xab\x30\x10" if fmt[1:2] == b"R" else b"\x10\x30\xab"
            self.assertEqual(rgb, pixel * (384 * 512))
            data = code["png"](rgb)
            self.assertEqual(zlib.decompress(data[41:-16]), (b"\0" + pixel * 384) * 512)

    def test_reject_empty_or_stale_primary(self):
        check = code["launcher_sample"]
        for fmt in ("XR24", "AR24"):
            for pixel in (bytes(3), b"\xff" * 3, b"\x33\x44\xff"):
                self.assertFalse(check(fmt, pixel * (384 * 512)))
        self.assertFalse(check("AR24", b""))

    def test_only_verified_tablet_focus_skips_the_settling_wait(self):
        from unittest.mock import Mock, patch
        check = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))["check"]
        vk = check.__globals__["vk"]
        with patch.dict(vk, snapshot=lambda _: (1, None, b"AR24", 25, b"home"),
                        png=lambda _: b"image", launcher_sample=lambda fmt, data: data == b"home"):
            for tablet, focus, waits in (("1", True, 0), ("1", False, 1), ("0", True, 1)):
                with tempfile.TemporaryDirectory() as work, \
                     patch.dict("os.environ", {"J72T_VM_BOUND_TABLET": tablet}, clear=True), \
                     patch("time.sleep") as sleep, \
                     patch.dict(check.__globals__, measure=Mock(side_effect=RuntimeError("first swipe"))):
                    with self.assertRaisesRegex(RuntimeError, "first swipe"):
                        check(None, Path(work), focus_delivered=focus)
                    self.assertEqual(sleep.call_count, waits)
                    if waits:
                        sleep.assert_called_once_with(.5)

    def test_tablet_style_rejects_blank_and_foreign_frames(self):
        from unittest.mock import patch
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        with patch.dict("os.environ", J72T_VM_TABLET_STYLE="private-trial"):
            for fmt in ("AR24", "XR24"):
                for rgb in (b"", b"\xff" * (384*512*3), b"\x10\x30\x99" * (384*512)):
                    self.assertFalse(code["launcher_sample"](fmt, rgb))
                    self.assertFalse(h4["drawer"](fmt, rgb))
            for grid in (b"", bytes(428*96)):
                self.assertFalse(h4["dock_sample"](grid))
                self.assertFalse(h4["drawer_sample"](grid))

    def test_canvas_separates_rasterization_profiles(self):
        from unittest.mock import patch
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        choose = code["tablet_digest"]
        for setting, expected in (("1", "canvas"), ("0", "normal")):
            with patch.dict("os.environ", J72T_VM_TABLET_STYLE="private-trial",
                            J72T_VM_LAUNCHER_CANVAS=setting):
                self.assertEqual(choose("normal", "canvas"), expected)
                self.assertEqual(h4["vk"]["tablet_digest"]("normal", "canvas"), expected)
                self.assertFalse(h4["drawer_sample"](bytes(428 * 96)))
                self.assertFalse(h4["dock_sample"](bytes(428 * 96)))
                self.assertFalse(h4["drawer"]("AR24", bytes(384 * 512 * 3)))
                self.assertFalse(code["launcher_sample"]("AR24", bytes(384 * 512 * 3)))
        self.assertNotEqual(code["HOME_COMPOSER_ROW"], code["CANVAS_APP_ROW"])
        for mode, pin in (("1", "HOME_COMPOSER_ROW"), ("0", "CANVAS_APP_ROW")):
            with patch.dict("os.environ", J72T_VM_HOME_COMPOSER=mode):
                self.assertEqual(code["canvas_app_row"](), code[pin])

    def test_app_renderer_selection(self):
        from unittest.mock import patch
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        for value, expected in (("", "normal"), ("/tmp/apps", "software")):
            with patch.dict("os.environ", J72T_VM_APP_CANVAS=value, J72T_VM_LAUNCHER_CANVAS="1"):
                self.assertEqual(h4["app_digest"]("normal", "software"), expected)
                for name in ("settings", "settings_uncovered", "downloads"):
                    self.assertFalse(h4[name]("AR24", bytes(384*512*3)))
                for name in ("settings_sample", "files_sample"):
                    self.assertFalse(h4[name](bytes(428*96)))

    def test_pinch_input_releases_both_tips(self):
        from unittest.mock import patch
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        send = h4["pinch_input"]
        for fail in (None, 4, 15):
            events = []
            def qmp(stream, op, **args):
                if op == "query-mice":
                    return [dict(current=True, absolute=True, name="QEMU HID Tablet")]
                self.assertEqual(op, "input-send-event")
                events.append(args["events"])
                if len(events) == fail:
                    raise RuntimeError("lost command")
            with patch.dict(send.__globals__, command=qmp), patch.object(h4["time"], "sleep"):
                if fail:
                    with self.assertRaisesRegex(RuntimeError, "lost command"):
                        send(None, True)
                else:
                    send(None, True)
                    self.assertEqual(len(events), 16)
                    self.assertEqual(events[0][-1]["data"], dict(button="left", down=True))
                    self.assertEqual(events[1][0]["data"], dict(button="right", down=True))
                    xs = [e[0]["data"]["value"] for e in events[2:14]]
                    self.assertTrue(all(a > b for a, b in zip(xs, xs[1:])))
            self.assertEqual(events[-2][0]["data"], dict(button="right", down=False))
            self.assertEqual(events[-1][0]["data"], dict(button="left", down=False))
        self.assertFalse(h4["spread_header"]("AR24", bytes(384*512*3)))
        self.assertFalse(h4["spread_header"]("AR24", bytes([255]) * 384*512*3))

    def test_reduced_home_timing_needs_three_exact_regions(self):
        from unittest.mock import patch
        import hashlib
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        probe = h4["reduced_home_sample"]
        sample = bytes(428 * 96)
        self.assertFalse(probe(sample))
        self.assertFalse(probe(sample[:-1]))
        # Model reviewed digests by region size and leave mutations unrecognized.
        original = hashlib.sha256
        pins = {18 * 39: "6e93edc1f6878e49fd0a5503516fb878756c114333491f8439957416d53da6a4",
                42 * 52: "829550fd84b29bb6753fa33461851851f361cdeb3646d5eb1de21178a55205a6",
                15 * 42: "589de31cbb5830e189f4992d0f7b707fa074bda9448aa9892fbce2697f263620"}
        def digest(data):
            if any(data) or len(data) not in pins:
                return original(data)
            return type("Digest", (), {"hexdigest": lambda self: pins[len(data)]})()
        with patch.object(hashlib, "sha256", digest):
            self.assertTrue(probe(sample))
            pins[15 * 42] = "3b0639f1d68f2c899a531cf4625bebcf85fa112b4b1ed986aab5baf4872bf114"
            self.assertTrue(probe(sample))
            for i in (3*96+45, 345*96+22, 413*96+20):
                damaged = bytearray(sample)
                damaged[i] = 1
                self.assertFalse(probe(damaged))
            with patch.dict("os.environ", J72T_VM_HOME_COMPOSER="1"):
                self.assertFalse(probe(sample))
                pins[42 * 52] = "39ae0dda7f87b32b3c867756d6d193b8da141f2968c6798ae2c006783834f67f"
                self.assertFalse(probe(sample))
                for dock in ("70ec7a0c2b530100f47199b13643199f1810b8a3bbd952740c16bb16157f57ad",
                             "e70f9e85549d2e3f5df197d8ecf8fc58790800d299894a0d1112258dbc68741f"):
                    pins[15 * 42] = dock
                    self.assertTrue(probe(sample))
                    for i in (3*96+45, 345*96+22, 413*96+20):
                        damaged = bytearray(sample)
                        damaged[i] = 1
                        self.assertFalse(probe(damaged))
            self.assertFalse(probe(sample))

    def test_pinch_finishes_above_tablet_minimum_span(self):
        from unittest.mock import patch
        send = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))["pinch_input"]
        xs = []
        def qmp(stream, op, **args):
            if op == "query-mice":
                return [dict(current=True, absolute=True, name="QEMU HID Tablet")]
            for event in args["events"]:
                data = event["data"]
                if data.get("axis") == "x":
                    xs.append(data["value"] * 383 / 32767)
        with patch.dict(send.__globals__, command=qmp), patch.object(send.__globals__["time"], "sleep"):
            send(None, False)
        spans = [2 * (258 - x) for x in xs]
        self.assertEqual(len(spans), 13)
        self.assertTrue(all(a > b for a, b in zip(spans, spans[1:])))
        self.assertGreater(min(spans), 32 * 160 / 25.4 / 2)
        self.assertLess(spans[-1] / spans[0], .6)

    def test_quick_tap_controls_reject_invalid_frames(self):
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        for label in ("clock", "search"):
            for rgb in (b"", bytes(384*512*3), b"\xff" * (384*512*3)):
                self.assertFalse(h4[label]("AR24", rgb))
                self.assertFalse(h4[label]("XR24", rgb))
            for grid in (b"", bytes(428*96), b"\xff" * (428*96)):
                self.assertFalse(h4[label+"_sample"](grid))

    def test_h4_input_boundaries(self):
        h4 = runpy.run_path(str(Path(__file__).with_name("h4-input-check.py")))
        for pixel in (bytes(3), bytes([255, 255, 255])):
            self.assertFalse(h4["drawer"]("AR24", pixel * (384 * 512)))
        self.assertFalse(h4["drawer"]("AB24", bytes(384 * 512 * 3)))
        self.assertFalse(h4["drawer"]("AR24", b""))
        self.assertFalse(h4["settings"]("AR24", bytes(384 * 512 * 3)))
        self.assertFalse(h4["settings"]("XR24", b""))
        self.assertFalse(h4["settings_sample"](bytes(428 * 96)))
        with self.assertRaisesRegex(ValueError, "private H4 test"):
            h4["run"](Path.cwd(), Path("unused"))

    def test_touch_baseline(self):
        from unittest.mock import patch
        timing = runpy.run_path(str(Path(__file__).with_name("measure-vm-tap.py")))
        baseline = timing["baseline"]
        expected = (6, b"buttons", b"navigation")
        with patch.dict(baseline.__globals__, {"screen": lambda *a, **k: next(copies)}):
            copies = iter([None, None, expected])
            self.assertEqual(baseline(None), expected)
        with patch.object(timing["time"], "monotonic", side_effect=[0, 0.251]):
            with self.assertRaisesRegex(RuntimeError, "No stable preview"):
                baseline(frame(seq=3))

    def test_settings_pair(self):
        import hashlib
        helpers = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
        read = helpers["settings_art"]
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            expected = {"odex": b"compiled", "vdex": b"verified"}
            for ext, content in expected.items():
                helpers["SETTINGS_ART"][ext] = ("unused", hashlib.sha256(content).hexdigest())
                with self.assertRaisesRegex(ValueError, "Missing Settings ART"):
                    read(root)
                (root / ("Settings." + ext)).write_bytes(content)
            self.assertEqual(read(root), expected)
            file = root / "Settings.vdex"
            file.write_bytes(b"stale")
            with self.assertRaisesRegex(ValueError, "Unexpected Settings ART"):
                read(root)
            file.unlink()
            file.symlink_to(root / "Settings.odex")
            with self.assertRaisesRegex(ValueError, "Missing Settings ART"):
                read(root)

    def test_light_animation(self):
        import io
        import zipfile
        make = runpy.run_path(str(Path(__file__).with_name("vm-boot-dots.py")))["animation"]
        for fps in (2, 4):
            with zipfile.ZipFile(io.BytesIO(make(fps))) as z:
                self.assertEqual(z.read("desc.txt"), f"384 128 {fps}\np 0 0 part0\n".encode())
                self.assertEqual(len(z.infolist()), 9)
                self.assertTrue(all(i.compress_type == zipfile.ZIP_STORED for i in z.infolist()))
                self.assertEqual(len({z.read(f"part0/{i:03}.png") for i in range(8)}), 8)
        with self.assertRaises(ValueError):
            make(0)

    def test_no_active_plane(self):
        for f in (frame(seq=0), frame(seq=3), frame(fb=0)):
            self.assertIsNone(sample(f))

    def test_reject_unexpected(self):
        for f in (frame(b"NV12"), frame(width=1024), frame()[:-1]):
            with self.assertRaises(ValueError):
                sample(f)

    def test_change_during_copy(self):
        class Window:
            count = 0
            def __getitem__(self, key):
                self.count += 1
                return frame(seq=2 if self.count < 3 else 4)[key]
        self.assertIsNone(sample(Window()))


if __name__ == "__main__":
    unittest.main()
