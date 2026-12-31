"""Synthetic evidence for comparison checks only. No Android images required."""
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import runpy
import tempfile
import unittest

app = runpy.run_path(str(Path(__file__).with_name("report-h4-apps.py")))
read = app["read"]


def log(frame=29.8, driver="packaged", late=None):
    lines = ["Private guest: guest1"] + app["required"]
    if driver == "packaged":
        lines += [app["packaged"], app["stock"]]
    else:
        lines += [app["converted"], *app["conversion"]]
        if driver == "two-clusters":
            lines.append("VM only: two raster clusters")
    lines += [f"{idx}.0s observed {name}" for idx, name in enumerate(app["suite"]["vm"]["REQUIRED"])]
    lines += ["Android activity time Launcher3 5100 ms",
              "10.0s observed armed recovery", "10.1s observed dual service timer",
              f"{frame}s observed AR24 launcher frame",
              "41.0s observed display pacing verified", "50.0s observed Settings ART verified",
              "51.0s observed system log retention verified"]
    for channel, steps in (("touch", "drawer return"),
                           ("app", "apps settings leave apps2 settings2 leave2"),
                           ("Files", "filemenu files fileexit filemenu2 files2 fileexit2")):
        for name in steps.split():
            if name.startswith(("drawer", "apps", "filemenu")):
                spec = 184, 392, 115, 3, 150.5
            elif name.startswith("settings"):
                spec = 118, 168, None, 9, 66.1
            elif name.startswith("files"):
                spec = 266, 89, None, 8, 66.1
            else:
                spec = 302, 498, None, 3 if name == "return" else 4, 65.2
            x, y, end, seconds, hold = spec
            row = dict(x=x, y=y, swipe_to=end, duration_s=seconds, hold_ms=hold,
                       frames=4, first_commit_ms=25.0, match_ms=None if name == late else 500.0)
            lines.append(f"VM {channel} {name} " + json.dumps(row))
    lines.append("VM H4 app drawer and Home verified")
    report, _ = app["suite"]["vm"]["evaluate"]("\n".join(lines))
    return "\n".join(lines + [report, ""])


class TestApps(unittest.TestCase):
    def test_drained_restart_uses_guest_time(self):
        rows = [[25, 1000000, 10, False], [95, 51000000, 12, True], [130, 81000000, 14, True]]
        data = dict(body_commits=dict(baseline=8, rows=rows), first_commit_ms=25, match_ms=130)
        log = ("VM PCM DMA samples [(7, 2, 8, 1, 4, 4), (7, 155, 8, 1, 4, 4)]\n"
               "VM PCM driver records [(7, 2, 55, 64, 64)]\nVM Files files2 " + json.dumps(data))
        diagnose = app["drained_restarts"]
        self.assertEqual(diagnose(log), [dict(pid=7, stop_ms=55, gap_ms=100,
                                              action="files2", sample_gap_ms=30)])
        self.assertNotIn("action", diagnose(log.replace("55, 64", "90, 64"))[0])
        self.assertNotIn("action", diagnose(log.replace("51000000", "55500000"))[0])
        for bad in (log.replace("64, 64", "64, 32"), log.replace("7, 155", "9, 155"),
                    log.replace("7, 155", "7, 40"), log + "\n" + log.splitlines()[-1]):
            with self.assertRaises(ValueError):
                diagnose(bad)

    def test_prepared_parallel_checks(self):
        import subprocess
        script = Path(__file__).with_name("test-h4-kvm.sh").read_text()
        begin = script.index("        tablet_mode=--tablet")
        end = script.index("    fi\n    if [[ ${J72T_VM_PREPARED:-} == panel-", begin)
        # Each mock waits for its peer. Sequential execution cannot pass.
        setup = """
src=.
J72T_VM_PACKAGE=/fixture
J72T_VM_NATIVE_SCAN=1
J72T_VM_PREPARED=""" + "a" * 64 + """
python3() {
    case "$2" in
        ./test-h4-scan.py) name=scan; peer=dual ;;
        ./test-h4-dual.py) name=dual; peer=scan ;;
        *) exit 3 ;;
    esac
    touch "$name"
    for i in {1..100}; do
        if [[ -f $peer ]]; then
            echo "$name finished"
            [[ $name != "$fail" ]]
            return
        fi
        sleep 0.01
    done
    return 4
}
"""
        for failure in ("none", "scan", "dual"):
            with tempfile.TemporaryDirectory() as cwd:
                run = subprocess.run(["bash", "-eu", "-c",
                                      "fail=" + failure + setup + script[begin:end] + "echo stage"],
                                     cwd=cwd, capture_output=True, text=True, timeout=5)
                self.assertIn("scan finished", run.stdout)
                self.assertIn("dual finished", run.stdout)
                self.assertEqual(run.returncode, int(failure != "none"), run.stderr)
                self.assertEqual("stage" in run.stdout.splitlines(), failure == "none")

    def test_launch_clock_includes_interpreter_start(self):
        import subprocess
        import time
        shell = Path(__file__).with_name("test-staged-nvme.sh").read_text()
        start = shell.index("    # Include interpreter launch")
        fragment = shell[start:shell.index('\nfi', start)]
        before = time.monotonic_ns()
        lower = time.clock_gettime_ns(time.CLOCK_BOOTTIME)
        cmd = 'extended=(); J72T_VM_LAUNCH_START=1\n' + fragment + '\necho "${extended[1]}"'
        marker, arg = subprocess.check_output(["bash", "-eu", "-c", cmd], text=True).splitlines()
        self.assertRegex(marker, r"^H4 host timing launch [0-9]+\.[0-9]{2}$")
        tick = int(marker.split()[-1].replace(".", "")) * 10000000
        self.assertLessEqual(lower, tick)
        self.assertLess(tick, time.clock_gettime_ns(time.CLOCK_BOOTTIME) + 10000000)
        self.assertLessEqual(before, int(arg.removeprefix("--start-ns=")))
        self.assertLessEqual(int(arg.removeprefix("--start-ns=")), time.monotonic_ns())

    def test_preparation(self):
        measure = app["preparation"]
        phases = "entry verify verified stage filesystem disk launch".split()
        rows = [f"H4 host timing {name} {i}.01" for i, name in enumerate(phases)]
        self.assertEqual(measure("", 28), {})
        data = measure("\n".join(rows), 28)
        self.assertEqual(data["runner_to_ready_s"], 34)
        self.assertEqual(data["runner_margin_ms"], -4000)
        for ready, expected in ((None, False), (23.9999, True), (24, False), (28, False)):
            result = measure("\n".join(rows), ready)
            self.assertIs(result["runner_to_ready_under_30_seconds"], expected)
        self.assertEqual(data["host_preparation_s"], 6)
        self.assertEqual(data["host_phases_s"]["archive"], 1)
        self.assertIsNone(measure("\n".join(rows), None)["runner_to_ready_s"])
        for broken in (rows[:-1], rows[::-1], rows*2, rows[:-1]+["H4 host timing launch 1.00"]):
            with self.assertRaises(ValueError):
                measure("\n".join(broken), 28)

    def test_stream_timing_units(self):
        pcm = dict(streaming=dict(stop_ms=36000, drained_ms=33400, age_ms=5,
                                  blocks=128, underruns=0, final=1),
                   refill_timing=dict(min_lead_frames=1568, longest_gap_us=180978),
                   stereo_markers=[None, [0, 3, "456", 130832]], active_before_request_ms=2500)
        timing = app["pcm_metrics"](pcm)
        self.assertEqual(timing["minimum_refill_lead_ms"], 32.667)
        self.assertEqual(timing["active_clip_start_ms"], 100)
        self.assertEqual(timing["maximum_refill_gap_ms"], 180.978)
        self.assertEqual(timing["last_frame_to_stop_ms"], 2605)
        self.assertEqual(timing["feeding_underruns"], 0)
        self.assertEqual(timing["final_counter"], 1)

    def test_prepared_series(self):
        from unittest.mock import patch
        series = app["prepared_series"]
        def log(i):
            return (f"Private guest: /dev/shm/j72t-staged-0000000{i}\n"
                    f"H4 host timing entry {i}.00\nVM exit scan finished\n")
        def sample(time):
            return dict(prepared_fixture_sha256="a"*64, bound_tablet_system=True,
                        startup_evidence_complete=True, display_cycle=True, host_preparation_s=2,
                        silent_pcm={"active_before_request_ms": 2500},
                        host_phases_s={"archive_and_fixture": 1.45}, runner_to_ready_s=time)
        def run(rows, logs):
            with patch.dict(series.__globals__, classic_shortcuts=lambda _: next(rows)):
                return series(logs)
        pair = [log(1), log(2)]
        self.assertTrue(run(iter([sample(28), sample(29.99)]), pair)["all_runner_to_ready_under_30_seconds"])
        self.assertFalse(run(iter([sample(28), sample(30)]), pair)["all_runner_to_ready_under_30_seconds"])
        audited = dict(sample(28), display_cycle={"power_event_counts": {"compositor_running": True}})
        self.assertTrue(run(iter([audited, audited]), pair)["compositor_audited_each_boot"])
        for mixed in ([audited, sample(28)], [sample(28), audited]):
            with self.assertRaisesRegex(ValueError, "audit coverage"):
                run(iter(mixed), pair)
        for mode in (0, 1):
            trial = dict(sample(28), hwc_predict=mode)
            self.assertEqual(run(iter([trial, trial]), pair)["hwc_predict"], mode)
            for other in (sample(28), dict(sample(28), hwc_predict=1 - mode)):
                with self.assertRaisesRegex(ValueError, "prediction settings"):
                    run(iter([trial, other]), pair)
            traced = dict(sample(28), tour_trace=mode)
            self.assertEqual(run(iter([traced, traced]), pair)["tour_trace"], mode)
            for other in (sample(28), dict(sample(28), tour_trace=1 - mode)):
                with self.assertRaisesRegex(ValueError, "transaction trace"):
                    run(iter([traced, other]), pair)
        phased = dict(sample(28), sf_phase_ms=6)
        self.assertEqual(run(iter([phased, phased]), pair)["sf_phase_ms"], 6)
        for other in (sample(28), dict(sample(28), sf_phase_ms=1)):
            with self.assertRaisesRegex(ValueError, "phase settings"):
                run(iter([phased, other]), pair)
        cached = dict(sample(28), sf_layer_cache=True)
        uncached = dict(sample(28), sf_layer_cache=False)
        for row in (cached, uncached):
            self.assertIs(run(iter([row, row]), pair)["sf_layer_cache"], row["sf_layer_cache"])
        for other in (cached, sample(28)):
            with self.assertRaises(ValueError):
                run(iter([uncached, other]), pair)
        panel = dict(sample(28), virtual_panel={"hz": 60})
        data = run(iter([panel, dict(panel, runner_to_ready_s=29.8)]), pair)
        self.assertEqual(data["minimum_margin_ms"], 200)
        self.assertEqual(data["host_preparation_s"], [2, 2])
        self.assertEqual(data["virtual_panel"], {"hz": 60})
        for rows in ([panel, sample(28)], [sample(28), panel]):
            with self.assertRaises(ValueError):
                run(iter(rows), pair)
        for logs in (pair[:1], [log(1)]*2, [log(1), log(2).replace("2.00", "1.00")]):
            with self.assertRaises(ValueError):
                run(iter([sample(28)]*2), logs)
        for bad in (dict(prepared_fixture_sha256="b"*64), dict(startup_evidence_complete=False),
                    dict(silent_pcm={"active_before_request_ms": 2500, "dma_module": "c"*64})):
            with self.assertRaises(ValueError):
                run(iter([sample(28), {**sample(28), **bad}]), pair)

    def test_fixture_timing(self):
        phases = "entry verify verified stage filesystem disk launch".split()
        rows = [f"H4 host timing {name} {i}.01" for i, name in enumerate(phases)]
        token = "a"*64
        markers = ["Verified H4 digest " + token, "H4 prepared input checks begin",
                   "H4 prepared input checks end"]
        lines = rows[:4] + markers + rows[4:6] + ["VM exit scan required", rows[-1]]
        data = app["preparation"]("\n".join(lines), 22)
        self.assertEqual(data["prepared_fixture_sha256"], token)
        self.assertEqual(data["host_phases_s"]["prepared_verification"], 1)
        pair = "H4 archive verification paired with prepared disk"
        combined = [pair] + lines[:4] + ["SHA256SUMS: OK"] + lines[4:]
        data = app["preparation"]("\n".join(combined), 22)
        self.assertEqual(data["host_phases_s"]["archive_and_fixture"], 1)
        for invalid in ([pair] + lines, combined + ["SHA256SUMS: OK"],
                        [pair] + lines + ["SHA256SUMS: OK"]):
            with self.assertRaises(ValueError):
                app["preparation"]("\n".join(invalid), 22)
        for bad in (lines[:-2], lines + markers, lines[1:], markers + rows,
                    lines[:6] + ["1s observed fake"] + lines[6:]):
            with self.assertRaises(ValueError):
                app["preparation"]("\n".join(bad), 22)

    @unittest.skipUnless(Path("/dev/shm").is_dir(), "Linux tmpfs")
    def test_init_log_variant(self):
        import os
        from unittest.mock import patch
        variant = runpy.run_path(str(Path(__file__).with_name("derive-h4-init.py")))
        helper = variant["prepared"]
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp, patch.dict(os.environ, {}, clear=True):
            root = Path(temp)
            fixture = root / "fixture"
            fixture.mkdir()
            args = b"test nr_cpus=2 j72t_return=420-dual console=null\n"
            for name in helper["FILES"]:
                (fixture / name).write_bytes(b"sample")
            (fixture / "args").write_bytes(args)
            (fixture / "preparation.log").write_bytes(b"VM H4 service timer required\n")
            token = helper["prepare"](fixture, root)
            digest = variant["derive"](token, root)
            self.assertNotEqual(token, digest)
            self.assertEqual(helper["identity"](fixture), token)
            self.assertEqual((fixture / "args").read_bytes(), args)
            new = root / ("h4-boot-" + digest)
            self.assertTrue((new / "disk1").samefile(fixture / "disk1"))
            self.assertFalse((new / "args").samefile(fixture / "args"))
            self.assertEqual((new / "args").read_bytes(), args.rstrip() + variant["SUFFIX"] + b"\n")
            self.assertNotEqual(helper["identity"](new), digest)
            with patch.dict(os.environ, J72T_VM_INIT_LOG="1"):
                self.assertEqual(helper["identity"](new), digest)
            with self.assertRaises(FileExistsError):
                variant["derive"](token, root)
            self.assertEqual(helper["identity"](fixture), token)
            with self.assertRaises(ValueError):
                variant["derive"](digest, root)

    @unittest.skipUnless(Path("/dev/shm").is_dir(), "Linux tmpfs")
    def test_paired_verification(self):
        from hashlib import sha256
        helper = runpy.run_path(str(Path(__file__).with_name("prepared-h4.py")))
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            root = Path(temp).resolve()
            fixture = root / "fixture"
            fixture.mkdir()
            for name in helper["FILES"]:
                (fixture / name).write_bytes(b"sample")
            token = helper["prepare"](fixture, root)
            archive = root / "archive"
            archive.mkdir()
            entry = archive / "content"
            entry.write_bytes(b"good")
            listing = sha256(b"good").hexdigest().encode() + b"  content\n"
            (archive / "SHA256SUMS").write_bytes(listing)
            def check(name):
                dest = root / name
                dest.mkdir()
                return helper["verify_pair"](dest, token, archive, root, sha256(listing).hexdigest())
            self.assertEqual(check("valid"), 1)
            from unittest.mock import patch
            import os
            with patch.dict(os.environ, J72T_VM_RECORD_TOUR="1"):
                with self.assertRaisesRegex(ValueError, "launch configuration"):
                    check("recording-mismatch")
            entry.write_bytes(b"bad")
            with self.assertRaisesRegex(ValueError, "archive digest"):
                check("bad-archive")
            entry.write_bytes(b"good")
            (fixture / "args").chmod(0o600)
            with self.assertRaisesRegex(ValueError, "read-only"):
                check("bad-fixture")

    @unittest.skipUnless(Path("/dev/shm").is_dir(), "Linux tmpfs")
    def test_prepared_disk(self):
        helper = runpy.run_path(str(Path(__file__).with_name("prepared-h4.py")))
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            root = Path(temp)
            work = root / "work"
            work.mkdir()
            for name in helper["FILES"]:
                (work / name).write_bytes(b"start")
            with (work / "disk1").open("ab") as f:
                f.truncate(1 << 25)
                f.write(b"end")
            token = helper["prepare"](work, root)
            def check(i):
                dest = root / str(i)
                dest.mkdir()
                helper["attach"](dest, token, root)
                self.assertTrue((dest / "disk1").samefile(work / "disk1"))
            check(1)
            check(2)
            disk = work / "disk1"
            disk.chmod(0o600)
            with self.assertRaises(ValueError):
                check(3)
            with disk.open("r+b") as f:
                f.seek(-1, 2)
                f.write(b"x")
            disk.chmod(0o400)
            with self.assertRaises(ValueError):
                check(4)
            folder = root / ("h4-boot-" + token)
            (folder / "Image").unlink()
            (folder / "Image").symlink_to(work / "Image")
            with self.assertRaisesRegex(ValueError, "read-only"):
                check(5)

    @unittest.skipUnless(Path("/dev/shm").is_dir(), "Linux tmpfs")
    def test_mapped_disk_matches_sparse_format(self):
        import mmap
        from hashlib import sha256
        digest = runpy.run_path(str(Path(__file__).with_name("prepared-h4.py")))["digest"]
        with tempfile.TemporaryDirectory(dir="/dev/shm") as temp:
            disk = Path(temp) / "disk1"
            page = mmap.PAGESIZE
            end = (120 << 30) + 7
            with disk.open("wb") as f:
                f.write(b"A" * page)
                f.seek(end - 7)
                f.write(b"trailer")
            disk.chmod(0o400)
            h = sha256(end.to_bytes(8, "big"))
            for start, payload in ((0, b"A" * page), (end - 7, b"trailer")):
                h.update(start.to_bytes(8, "big"))
                h.update((start + len(payload)).to_bytes(8, "big"))
                h.update(payload)
            self.assertEqual(digest(disk), h.hexdigest())
            # Explicit zero pages are part of the sparse layout.
            disk.chmod(0o600)
            with disk.open("r+b") as f:
                f.seek(page * 3)
                f.write(bytes(page))
            disk.chmod(0o400)
            self.assertNotEqual(digest(disk), h.hexdigest())

    def test_archive_parallel_checks_every_size(self):
        from hashlib import sha256
        verify = runpy.run_path(str(Path(__file__).with_name("verify-h4-archive.py")))["verify"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            contents = {"empty": b"", "small": b"a", "large": b"b" * (1 << 20),
                        "largest": b"c" * ((1 << 20) + 1)}
            listing = b""
            for name, data in contents.items():
                (root / name).write_bytes(data)
                listing += f"{sha256(data).hexdigest()}  {name}\n".encode()
            pin = sha256(listing).hexdigest()
            (root / "SHA256SUMS").write_bytes(listing)
            self.assertEqual(verify(root, pin), len(contents))
            for name, data in contents.items():
                (root / name).write_bytes(data[:-1] + b"!")
                with self.assertRaisesRegex(ValueError, "archive digest"):
                    verify(root, pin)
                (root / name).write_bytes(data)

    def test_archive_hashes(self):
        from hashlib import sha256
        verify = runpy.run_path(str(Path(__file__).with_name("verify-h4-archive.py")))["verify"]
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            image = root / "system.img"
            image.write_bytes(b"image")
            manifest = root / "SHA256SUMS"
            line = sha256(b"image").hexdigest().encode() + b"  system.img\n"
            manifest.write_bytes(line)
            digest = sha256(line).hexdigest()
            self.assertEqual(verify(root, digest), 1)
            with self.assertRaises(ValueError):
                verify(root)
            image.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                verify(root, digest)
            image.write_bytes(b"image")
            for bad in (b"", line*2, line.replace(b"system", b"../system"), line+b"?"):
                manifest.write_bytes(bad)
                with self.assertRaises(ValueError):
                    verify(root, sha256(bad).hexdigest())
            manifest.write_bytes(line)
            image.unlink()
            with self.assertRaises(ValueError):
                verify(root, digest)

    def test_native_marker_search(self):
        lines = ["VM native log marker search " + s for s in ("required", "enabled", "exit scan")]
        options = app["vm_options"]
        self.assertTrue(options("\n".join(lines))["native_marker_search"])
        self.assertNotIn("native_marker_search", options(""))
        for bad in (lines[:2], lines[1:], lines[::2], lines[::-1], lines*2, [*lines, lines[0]+"?"]):
            with self.assertRaises(ValueError):
                options("\n".join(bad))

    def test_extra_recording_time_only_for_combined_display_cycle(self):
        import subprocess
        shell = Path(__file__).with_name("test-staged-nvme.sh").read_text()
        script = shell[shell.index("limit=110"):shell.index("# Additional gestures")] + 'echo "$limit"'
        for record, cycle, expected in ((0, 0, 220), (1, 0, 220), (0, 1, 220), (1, 1, 265)):
            env = dict(J72T_VM_BOUND_TABLET="1", J72T_VM_CLOCK_CANVAS="bound", J72T_VM_SHORTCUT_TEST="1",
                       J72T_VM_RECORD_TOUR=str(record), J72T_VM_DISPLAY_CYCLE=str(cycle))
            self.assertEqual(int(subprocess.check_output(["bash", "-eu", "-c", script], env=env)), expected)

    def test_primary_timing(self):
        rows = [[25, 1000000, 10, False], [95, 51000000, 12, True],
                [130, 81000000, 14, True]]
        data = dict(body_commits=dict(baseline=8, rows=rows), first_commit_ms=25, match_ms=130)
        timing = app["body_timing"]
        self.assertEqual(timing(data), dict(observed=3, changed=2, unobserved=0,
                         target_ms=130, longest_gap_ms=50, longest_body_gap_ms=30, commits_per_second=25))
        for col, bad in ((0, 20), (1, 1000000), (2, 11), (2, 10), (2, 8), (3, 1)):
            old = rows[1][col]
            rows[1][col] = bad
            with self.assertRaises(ValueError):
                timing(data)
            rows[1][col] = old
        for item in (dict(match_ms=90), dict(first_commit_ms=11)):
            with self.assertRaises(ValueError):
                timing(dict(data, **item))
        rows[0][3], rows[1][3] = True, False
        self.assertEqual(timing(data)["longest_body_gap_ms"], 80)
        rows[2][2] = 16
        self.assertEqual(timing(data)["unobserved"], 1)
        self.assertIsNone(timing(data)["longest_gap_ms"])
        self.assertIsNone(timing(data)["commits_per_second"])

    def test_z2_contact_timing(self):
        read = app["z2_timings"]
        rows, gestures = [], []
        for i in range(1, 25):
            start = i * 1_000_000_000
            rows.append([i, start, start + 10_000, start + 65_000_000, start + 65_005_000])
            if i <= 22:
                gestures.append((str(i), dict(first_ms=110, hold_ms=65, duration_s=3,
                    body_commits=dict(rows=[[110, start + 100_000_000, 2, True],
                                            [260, start + 250_000_000, 4, True]]))))
        result = read(rows, gestures)
        self.assertEqual(result["contacts"], 24)
        self.assertEqual(result["medians"], dict(press_us=10, release_us=5,
            hold_ms=65, sent_to_content_ms=99.99, sent_to_target_ms=249.99,
            released_to_content_ms=34.995, released_to_target_ms=184.995, content_to_target_ms=150))
        held = [[*rows[0][:3], 1_150_000_000, 1_150_005_000], *rows[1:]]
        swipe = [("1", dict(gestures[0][1], hold_ms=150)), *gestures[1:]]
        self.assertEqual(read(held, swipe)["actions"]["1"]["released_to_content_ms"], -50.005)
        for bad in (rows[:-1], rows[1:], rows[::-1], rows + rows[-1:]):
            with self.assertRaises(ValueError):
                read(bad, gestures)
        for col, bad in ((0, True), (1, 0), (2, 999999999), (3, 1300000000), (4, 2100000000)):
            with self.assertRaises(ValueError):
                read([[*rows[0][:col], bad, *rows[0][col+1:]], *rows[1:]], gestures)
        with self.assertRaises(ValueError):
            read(rows, gestures[::-1])

    def test_response_regions_keep_early_nav_separate(self):
        make = lambda x, y, dest=None: dict(
            first_commit_ms=60, nav_ms=68, first_ms=604, major_ms=925, match_ms=1026,
            duration_s=3, x=x, y=y, swipe_to=dest)
        rows = ([("drawer", make(184, 392, 115)) for _ in range(5)]
                + [("return", make(302, 498)) for _ in range(9)]
                + [("settings", make(118, 168)) for _ in range(4)]
                + [("tapFiles", make(221, 391)) for _ in range(4)])
        measure = app["response_times"]
        self.assertEqual(measure(rows)["home"], dict(count=9, commit=60, nav=68,
                                                     content=604, major=925, target=1026))
        # Content and destination ranks differ. Subtracting their
        # separate medians would give 300 ms instead of 110 ms.
        varied = [(name, data.copy()) for name, data in rows]
        for (_, row), start, end in zip(varied[:5], (100, 200, 300, 500, 600),
                                       (600, 300, 410, 600, 1000), strict=True):
            row.update(first_ms=start, major_ms=start + 20, match_ms=end)
        self.assertEqual(measure(varied, intervals=True)["swipe"], dict(
            count=5, input_to_commit=60, commit_to_content=240, content_to_major=20,
            major_to_target=90, content_to_target=110))
        rows[0][1]["nav_ms"] = None
        self.assertIsNone(measure(rows)["swipe"]["nav"])
        for field, value in (("first_ms", 59), ("major_ms", 603), ("major_ms", 1027),
                             ("first_ms", float("nan")), ("nav_ms", 20), ("nav_ms", False)):
            with self.assertRaises(ValueError):
                measure([("drawer", dict(rows[0][1], **{field: value})), *rows[1:]])
        with self.assertRaises(ValueError):
            measure(rows[1:])

    def test_phase_requires_timed_panel_tour(self):
        import subprocess
        shell = Path(__file__).with_name("run-h4-reduced-motion.sh").read_text()
        parse = shell[:shell.index('[[ $(uname -m)')] + '\n[[ $record == 1 && $panel_timing == 1 ]]\necho "$sf_phase"'
        args = ["--panel-timing", "--bound-tablet", "--six-burst-pcm", "--record",
                str(Path(__file__).resolve()), "tablet", "vm", "h4", "apps", "touch", "classic",
                "module", "--display-cycle"]
        def run(mode, tail):
            return subprocess.run(["bash", "-c", parse, "test", "--prepare-boot", "--native-scan",
                                   "--sf-phase-ms", mode, *tail], capture_output=True, text=True)
        for mode in ("1", "6"):
            result = run(mode, args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), mode)
        for mode, tail in (("0", args), ("2", args), ("6", args[1:]), ("1", []), ("6", args[:3]+args[4:])):
            self.assertEqual(run(mode, tail).returncode, 2)

    def test_transaction_trace_requires_recorded_six_burst(self):
        import subprocess
        shell = Path(__file__).with_name("run-h4-reduced-motion.sh").read_text()
        parse = shell[:shell.index('[[ $(uname -m)')] + '\n[[ $record == 1 && $six_burst == 1 ]]\necho "$tour_trace"'
        args = ["--bound-tablet", "--six-burst-pcm", "--record", str(Path(__file__).resolve()),
                "tablet", "vm", "h4", "apps", "touch", "classic", "module", "--display-cycle"]
        def run(mode, tail):
            return subprocess.run(["bash", "-c", parse, "test", "--sf-transaction-trace", mode, *tail],
                                  capture_output=True, text=True)
        for mode in ("0", "1"):
            result = run(mode, args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), mode)
        for mode, tail in (("2", args), ("0", args[1:]), ("1", []), ("", args), ("0", args[:2]+args[3:])):
            self.assertEqual(run(mode, tail).returncode, 2)

    def test_hwc_profile_requires_timed_six_burst(self):
        import subprocess
        shell = Path(__file__).with_name("run-h4-reduced-motion.sh").read_text()
        parse = shell[:shell.index('[[ $(uname -m)')] + '\n[[ $timed_touch == 1 && $six_burst == 1 ]]\necho "$hwc_predict"'
        args = ["--timed-touch", "--bound-tablet", "--six-burst-pcm", str(Path(__file__).resolve()),
                "tablet", "vm", "h4", "apps", "touch", "classic", "module", "--display-cycle"]
        def run(mode, tail):
            return subprocess.run(["bash", "-c", parse, "test", "--hwc-predict", mode, *tail],
                                  capture_output=True, text=True)
        for mode in ("0", "1"):
            result = run(mode, args)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), mode)
        for mode, tail in (("2", args), ("0", args[1:]), ("1", []), ("", args)):
            self.assertEqual(run(mode, tail).returncode, 2)

    def test_reprime_keeps_active_probe_and_stream(self):
        import subprocess
        shell = Path(__file__).with_name("run-h4-reduced-motion.sh").read_text()
        parse = shell[:shell.index('[[ $(uname -m)')] + """
[[ $bound_tablet == 1 && $1 == tablet && $submitted == active &&
   $bounded_pcm == stream && $timing_pcm == 1 && $reserve == 1 ]]
echo "$reprime"
"""
        for flag, expected in (("--active-pcm", "0"), ("--reprime-pcm", "1")):
            result = subprocess.run(["bash", "-c", parse, "test", "--bound-tablet", flag,
                                     str(Path(__file__).resolve()), "tablet", "vm", "h4", "apps",
                                     "touch", "classic", "module", "--display-cycle"],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), expected)

    def test_tablet_power_cycle_preserves_dedicated_profile(self):
        import subprocess
        shell = Path(__file__).with_name("run-h4-reduced-motion.sh").read_text()
        parse = shell[:shell.index('[[ $(uname -m)')] + '\n[[ $bound_tablet == 1 && $1 == tablet ]]'
        base = ["tablet", "vm", "h4", "apps", "touch", "classic"]
        for record in ([], ["--record"]):
            for end in ([], ["module", "--display-cycle"], ["module"], ["module", "--lights"],
                        ["module", "--display-cycle", "camera"], ["module", "--display-cycle", "next", "bad"]):
                valid = len(end) == 0 or end == ["module", "--display-cycle"]
                result = subprocess.run(["bash", "-c", parse, "test", "--bound-tablet",
                                         *record, *base, *end], capture_output=True)
                self.assertEqual(result.returncode, 0 if valid else 2, (record, end, result.stderr))
        for bad in ([], base[:-1] + ["pinch"], ["--ui-sample"] + base[1:], ["--record", "--record"] + base[1:]):
            result = subprocess.run(["bash", "-c", parse, "test", "--bound-tablet", *bad], capture_output=True)
            self.assertEqual(result.returncode, 2)
        for end in ([], ["module", "--display-cycle"], ["module", "--display-cycle", "camera"]):
            for extra in ([], ["--sf-overlap"]):
                result = subprocess.run(["bash", "-c", parse, "test", "--bound-tablet", *extra, "--pcm",
                                         str(Path(__file__).resolve()), *base, *end], capture_output=True)
                self.assertEqual(result.returncode, 0 if len(end) == 2 else 2, (end, result.stderr))
        result = subprocess.run(["bash", "-c", parse, "test", "--bound-tablet", "--sf-overlap",
                                 *base, "module", "--display-cycle"], capture_output=True)
        self.assertEqual(result.returncode, 2)

    def test_systemui_variants_are_identified_separately(self):
        lines = [app["converted"], *app["conversion"],
                 "VM only: Launcher3 tablet Canvas with matched ART",
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
                 "VM H4 window pixels and queues verified"]
        for label, field in (("control", "systemui_driver_control"), ("codegen", "systemui_fast_codegen"),
                             ("shortspin", "systemui_short_spin"), ("geometry", "systemui_geometry_codegen")):
            marks = [f"VM SystemUI {label} required", f"VM SystemUI {label} verified"]
            self.assertEqual(app["profile"](lines + marks), "tablet-canvas")
            self.assertTrue(app["vm_options"]("\n".join(marks))[field])
            for invalid in (lines + marks[:1], lines + marks[::-1], lines[:-1] + marks,
                            lines + marks + [app["stock"]], lines + marks * 2,
                            lines + marks + ["VM SystemUI control required"]):
                with self.assertRaises(ValueError):
                    app["profile"](invalid)

    def test_runner_requires_the_selected_driver_marker(self):
        import subprocess
        shell = Path(__file__).with_name("run-h4-reduced-motion.sh").read_text()
        parse = shell[shell.index("ui_driver="):shell.index("\nfi\n", shell.index("ui_driver=")) + 4]
        verify = shell[shell.rindex('if [[ -n $ui_driver ]]'):].split("\nfi\n", 1)[0] + "\nfi\n"
        script = "set -eu\nresult=.\n" + parse + verify
        with tempfile.TemporaryDirectory() as work:
            directory = Path(work)
            (directory / "driver").touch()
            for flag, expected in (("--short-spin", "shortspin"), ("--ui-driver", "codegen"),
                                   ("--ui-geometry", "geometry"), ("--ui-timing", "spans"),
                                   ("--ui-control", "control")):
                for marker in (expected, "codegen" if expected != "codegen" else "shortspin"):
                    (directory / "guest.log").write_text(f"VM SystemUI {marker} verified\n")
                    result = subprocess.run(["bash", "-c", script, "test", flag, "driver", "next"], cwd=directory)
                    self.assertEqual(result.returncode, int(marker != expected), (flag, marker))

    def test_bound_tablet_requires_the_unchanged_system_and_all_apps(self):
        evidence = ["VM H4 bound tablet required",
                    "PASS system.img 1409286144 bytes, clean header and matching bound digest",
                    app["packaged"], app["stock"],
                    "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
                    "VM H4 bound tablet unchanged system verified",
                    "VM only: software Canvas apps Settings and DocumentsUI",
                    "VM DeskClock main activity software Canvas verified",
                    "VM software press feedback verified",
                    "VM only: Launcher3 tablet Canvas with matched ART",
                    "VM SystemUI startup record rechecked after navigation"]
        options = app["vm_options"]
        self.assertTrue(options("\n".join(evidence))["bound_tablet_system"])
        extra = ["VM SurfaceFlinger overlap required", "VM tablet PCM without camera replacement required",
                 "7.200s observed SF GL backpressure disabled"]
        verify = lambda patch: options("\n".join(evidence[:-1] + patch + evidence[-1:]))
        self.assertIs(verify(extra)["sf_gl_backpressure"], False)
        for phase in (1, 6):
            request = f"VM SF phase ms requested {phase}"
            observed = f"7.200s observed SF phase ms {phase}"
            home = "24.000s observed AR24 launcher frame"
            self.assertEqual(verify([request, observed, home])["sf_phase_ms"], phase)
            for bad in ([request], [observed], [request, home, observed], [observed, request, home],
                        [request, observed[:-1] + str(7-phase), home], [request, observed, observed, home],
                        [request[:-1]+"0", observed[:-1]+"0", home]):
                with self.assertRaises(ValueError):
                    verify(bad)
        for mode in (0, 1):
            for label, key in (("HWC prediction", "hwc_predict"), ("SF transaction trace", "tour_trace")):
                request = f"VM {label} requested {mode}"
                observed = f"7.200s observed {label} {mode}"
                home = "24.000s observed AR24 launcher frame"
                self.assertEqual(verify([request, observed, home])[key], mode)
                for bad in ([request], [observed], [request, home, observed], [observed, request, home],
                            [request, observed[:-1] + str(1 - mode), home], [request, observed, observed, home]):
                    with self.assertRaises(ValueError):
                        verify(bad)
        for state in ("false", "true"):
            request = "VM SurfaceFlinger layer cache requested " + state
            marker = "7.200s observed SF layer cache " + state
            home = "24.000s observed AR24 launcher frame"
            other = marker.replace(state, "false" if state == "true" else "true")
            self.assertIs(verify([request, marker, home])["sf_layer_cache"], state == "true")
            for bad in ([request], [marker], [request, other, home], [request, marker, marker, home],
                        [request, home, marker], [request, marker], [marker, request, home],
                        [request, marker, home] + extra):
                with self.assertRaises(ValueError):
                    verify(bad)
        candidate = ("VM offline Codec2 candidate verified "
                     "2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae")
        tap = [candidate, "VM tap aidl original audio APEX verified",
               "21.200s observed boot completed", "59.400s observed tap decoded"]
        self.assertEqual(verify(tap)["original_audio_apex"], {
            "selector": "aidl", "decoded_effect": "Effect_Tick.ogg", "playback_tested": False})
        self.assertEqual(verify([tap[1].replace("aidl", "stock")] + tap[2:])[
            "original_audio_apex"]["selector"], "stock")
        spec = runpy.run_path(str(Path(__file__).with_name("h4-tablet-codec.py")))
        packaged = ["VM bound Codec2 initrd verified " + spec["INITRD"],
                    "VM bound Codec2 vendor verified " + spec["PAIR"]["vendor.img"],
                    "VM tap packaged original audio APEX verified", *tap[2:]]
        self.assertEqual(verify(packaged)["original_audio_apex"]["selector"], "packaged")
        for invalid in (packaged[1:], [packaged[1], packaged[0], *packaged[2:]],
                        [candidate, *packaged[2:]], [packaged[0], packaged[1] + "0", *packaged[2:]],
                        packaged + ["VM silent PCM required"], packaged + [candidate]):
            with self.assertRaises(ValueError):
                verify(invalid)
        for invalid in (tap[1:], tap[:-1], tap[::-1], tap * 2, [candidate + "0"] + tap[1:],
                        tap + ["61.000s observed tap failed"], tap + ["VM silent PCM required"],
                        tap[:-1] + ["23.000s observed tap decoded"]):
            with self.assertRaises(ValueError):
                verify(invalid)
        for invalid in (extra[:-1], extra[1:], extra[::-1], extra * 2, [extra[0], extra[-1]]):
            with self.assertRaises(ValueError):
                verify(invalid)
        for i in range(len(evidence)):
            with self.assertRaises(ValueError):
                options("\n".join(evidence[:i] + evidence[i+1:]))
        for bad in (evidence[::-1], evidence * 2, evidence + ["VM SystemUI control verified"]):
            with self.assertRaises(ValueError):
                options("\n".join(bad))

    def test_short_spin_is_an_experiment_only(self):
        marker = "VM SystemUI shortspin verified"
        for other in ("control", "geometry", "codegen", "shortspin"):
            with self.assertRaises(ValueError):
                app["vm_options"](marker + "\nVM SystemUI " + other + " verified")
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "guest.log"
            path.write_text("VM SystemUI shortspin required\n" + marker)
            with self.assertRaisesRegex(ValueError, "single-guest"):
                app["summarize"]([path])

    def test_drawing_measurements(self):
        draw = runpy.run_path(str(Path(__file__).with_name("h4-draw-test.py")))
        report = "".join(f"Draw {i} submit to idle {10-i}.123 ms, mismatched pixels 0\n" for i in range(3))
        end = "PASS cold and repeated triangle coverage, interpolation and clear pixels"
        self.assertEqual(draw["times"](report + end), [10.123, 9.123, 8.123])
        for bad in (report, end, report + report + end, report.replace("pixels 0", "pixels 1") + end,
                    report.replace("Draw 1", "Draw 2") + end, report.replace("10.123", "nan") + end):
            with self.assertRaises(ValueError):
                draw["times"](bad)

    def test_geometry_and_driver_timing(self):
        marker = "VM only: LLVM fast vertex and setup code generation\n"
        swizzle = log(driver="swizzle")
        self.assertEqual(read(marker + swizzle)[1], "geometry")
        small = "VM only: LLVM fast geometry and small single-sample targets\n"
        self.assertEqual(read(small + swizzle)[1], "small")
        for bad in (small + marker + swizzle, small + log(), small + small + swizzle,
                    marker + log(), marker + marker + swizzle, marker + log(driver="two-clusters"),
                    "VM diagnostic SwiftShader timings enabled\n" + swizzle):
            with self.assertRaises(ValueError):
                read(bad)

    def test_drawer_uses_boot_clock(self):
        plain = log()
        _, _, home, row = read(plain)
        clock = app["drawer_time"]
        self.assertIsNone(clock(plain, home, row))
        parts = plain.split('"hold_ms"')
        timed = parts[0] + "".join(f'"input_since_boot_ms": {30000+i*10000}, "hold_ms"' + part
                                   for i, part in enumerate(parts[1:]))
        self.assertEqual(clock(timed, home, row), 30.5)
        self.assertIsNone(clock(timed, home, dict(row, drawer=None)))
        for bad in ("100", "38000", "NaN", "null", "true"):
            with self.assertRaises(ValueError):
                clock(timed.replace('30000, "hold_ms"', bad + ', "hold_ms"', 1), home, row)
        with self.assertRaises(ValueError):
            clock(timed.replace("input_since_boot_ms", "old", 1), home, row)

    def test_first_home_check_timing(self):
        sample = ('VM initial Home samples {"status_pending": 1, "launcher_pending": 0, '
                  '"sequence": 15, "elapsed_ms": 85.2}')
        check = "VM home check start ms 24800.0 duration ms 95.3"
        proof = sample + "\n" + check
        read = app["initial_home"]
        self.assertEqual(read(check, 24.6, 24900), {})
        data = read(proof, 24.6, 24900)
        self.assertEqual((data["focus_to_check_ms"], data["check_to_input_ms"]), (200, 4.7))
        for bad in (proof + "\n" + sample, check + "\n" + sample, sample,
                    proof.replace("85.2", "NaN"), proof.replace("85.2", "115.0"),
                    proof.replace("15,", "0,"), proof.replace("24800", "24500"),
                    proof.replace("95.3", "101.0")):
            with self.assertRaises(ValueError):
                read(bad, 24.6, 24900)

    def test_complete_first_swipe_deadline(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "timing.log"
            with redirect_stdout(io.StringIO()) as output:
                path.write_text(log(27.5))
                self.assertEqual(app["summarize"]([path], require_drawer=True), 1)
                for start, expected in ((29499.9, 0), (29500, 1), (29800, 1)):
                    parts = log(27.5).split('"hold_ms"')
                    path.write_text(parts[0] + "".join(
                        f'"input_since_boot_ms": {start+i*10000}, "hold_ms"' + part
                        for i, part in enumerate(parts[1:])))
                    self.assertEqual(app["summarize"]([path], require_drawer=True), expected)
                    self.assertEqual(app["summarize"]([path]), 0)
                self.assertIn("first swipe to drawer median 500.0 ms", output.getvalue())

    def test_shadow_experiment_is_separate(self):
        marker = "VM only: Launcher3 software white shadow with matched ART\n"
        stage = "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
        candidate = stage + marker
        self.assertEqual(read(candidate + log())[1], "launcher-shadow")
        for bad in (marker + log(), stage + log(), marker + candidate + log(),
                    candidate + log(driver="swizzle"), candidate + stage + log(),
                    candidate + "VM system server image speed\n" + log(),
                    candidate + "VM SF tracing enabled required\n" + log(),
                    candidate + "VM extra ART speed required\n" + log()):
            with self.assertRaises(ValueError):
                read(bad)

    def test_styled_geometry_pair(self):
        pair = "VM only: verified tablet style geometry pairing\n"
        geometry = "VM only: LLVM fast vertex and setup code generation\n"
        theme = "VM only: Launcher3 tablet style with matched ART\n"
        image = "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
        valid = pair + geometry + theme + image + log(driver="swizzle")
        self.assertEqual(read(valid)[1], "tablet-geometry")
        for marker in (pair, geometry, theme, image):
            for bad in (valid.replace(marker, ""), marker + valid):
                with self.assertRaises(ValueError):
                    read(bad)
        for bad in (pair + geometry + theme + image + log(), valid.replace("tablet style with", "software white shadow with"),
                    valid.replace(geometry, "VM only: LLVM fast geometry and small single-sample targets\n")):
            with self.assertRaises(ValueError):
                read(bad)

    def test_window_confirmation_requires_paired_allocation_and_decode(self):
        stages = ["VM HEVC release probe staged", "VM H4 YV12 allocator verified",
                  "VM H4 FP16 client allocator verified", "VM H4 RGB10_A2 windows required",
                  "VM HEVC pixels and looper exit verified", "VM H4 window pixels and queues verified"]
        read = app["vm_options"]
        windows = read("\n".join(stages))["egl_windows"]
        self.assertEqual(windows["formats"], ["RGBA8", "RGB10_A2", "FP16"])
        self.assertEqual((windows["pixels_read"], windows["frames_queued"]), (6, 3))
        self.assertNotIn("egl_windows", read("\n".join(stages[:3])))
        for i in range(len(stages)):
            for bad in (stages[:i] + stages[i+1:], stages + [stages[i]], stages[::-1]):
                with self.assertRaises(ValueError):
                    read("\n".join(bad))

    def test_experimental_composer_needs_its_own_complete_run(self):
        lines = ["VM HEVC release probe staged", "VM H4 format service verified",
                 "VM H4 composer replacement verified", "VM H4 YV12 allocator verified",
                 "VM H4 FP16 client allocator verified", "VM H4 RGB10_A2 windows required",
                 "VM HEVC pixels and looper exit verified", "VM H4 window pixels and queues verified"]
        read = app["vm_options"]
        self.assertTrue(read("\n".join(lines))["experimental_composer"])
        for bad in (lines[2:], lines[:3], lines + [lines[2]], lines + ["VM SystemUI control verified"],
                    lines[:1] + lines[1:3][::-1] + lines[3:]):
            with self.assertRaises(ValueError):
                read("\n".join(bad))

    def test_live_graphics_report(self):
        lines = ["Verified H4 digest " + "b"*64, "VM init kernel logging requested",
                 "VM expanded init log verified",
                 "VM graphics service domains {'vendor.graphics.allocator': 672, "
                 "'vendor.hwcomposer-3': 683, 'surfaceflinger': 707}",
                 "VM SystemUI startup record rechecked after navigation",
                 "VM graphics domains matched init properties and logd"]
        report = app["vm_options"]
        log = "\n".join(lines)
        self.assertEqual(report(log)["graphics_service_pids"],
                         dict(allocator=672, composer=683, surfaceflinger=707))
        pending = (r"VM graphics property pending No complete b'init.svc.surfaceflinger\x00' value, "
                   "names=1, aligned=1, crossing_16k=1")
        retried = "\n".join(lines[:-1] + [pending, lines[-1]])
        self.assertEqual(report(retried)["graphics_property_retry"]["key"], "init.svc.surfaceflinger")
        for bad in (log + "\n" + pending, retried.replace("names=1", "names=0"),
                    retried.replace(lines[-1], ""), retried.replace(pending, pending + "\n" + pending)):
            with self.assertRaises(ValueError):
                report(bad)
        panel = log + "\n1.011s observed virtual panel dimensions\nVM panel AR24 composer verified 683"
        self.assertEqual(report(panel)["virtual_panel"]["hz"], 60)
        with self.assertRaisesRegex(ValueError, "independent"):
            report(panel + "\nVM Android compositor audit required")
        before = "VM SurfaceFlinger property tree before sleep 488"
        after = "VM SurfaceFlinger property tree after navigation 488"
        marked = panel.replace(lines[4], "\n".join([before, lines[4], after]))
        self.assertEqual(report(marked)["surfaceflinger_property_offset"], 488)
        retry = "VM graphics property pending No complete SurfaceFlinger property tree"
        self.assertEqual(report(marked.replace(after, retry + "\n" + after))["graphics_property_retry"],
                         {"key": "surfaceflinger_tree"})
        for bad in (marked.replace(after, after + "\n" + retry),
                    marked.replace(after, ""), marked.replace(before, after),
                    marked.replace("488", "489"), marked.replace("488", "16268"),
                    marked.replace(after, after.replace("488", "484"))):
            with self.assertRaises(ValueError):
                report(bad)
        with self.assertRaises(ValueError):
            report(panel.replace("verified 683", "verified 707"))
        for bad in (log.replace("683", "672"), log.replace("707", "4194304"),
                    "\n".join(lines[:-1]), "\n".join(lines[:3] + lines[4:]),
                    "\n".join(lines[:4]+lines[4:][::-1]), log+"\n"+lines[3]):
            with self.assertRaises(ValueError):
                report(bad)

    def test_vm_options_keep_full_power_evidence(self):
        samples = {"primary": 4, "copy": 3, "uptime_s": [34.1, 60.6, 90.1, 120.4]}
        proof = ("VM software press feedback verified\nVM init kernel logging requested\n"
                 "VM expanded init log verified\n"
                 "VM synthetic power required\nVM battery icons verified offline charging unplugged\n"
                 "VM BatteryService samples " + json.dumps(samples) + "\n"
                 "VM synthetic power verified offline USB AC unplugged\n")
        read = app["vm_options"]
        self.assertEqual(read(""), {})
        self.assertEqual(read(proof), dict(battery_samples=samples, software_press_feedback=True,
                                          init_kernel_logging_requested=True))
        for bad in (proof * 2, proof.replace("VM expanded init log verified", ""),
                    proof.replace('"primary": 4', '"primary": 3'),
                    proof.replace("34.1", "39.0"), proof.replace("90.1, ", ""),
                    proof.replace("VM synthetic power required", "")):
            with self.assertRaises(ValueError):
                read(bad)

    def test_canvas_press_resources(self):
        from xml.etree import ElementTree as ET
        root = Path(__file__).resolve().parent
        press = runpy.run_path(str(root / "h4-press.py"))
        source = (root / "tablet-style/TabletHeader.java").read_text()
        replacement = press["press_header"](source)
        self.assertNotIn("RippleDrawable", replacement)
        with self.assertRaises(ValueError):
            press["press_header"](replacement)
        tree = ET.parse(root / "tablet-style/feedback" / Path(press["NAV"]).name).getroot()
        self.assertEqual(tree.tag, "selector")
        android = "{http://schemas.android.com/apk/res/android}"
        self.assertEqual(len(tree), 4)
        for item, state in zip(tree, ["pressed", "focused", "hovered"]):
            self.assertEqual(item.attrib, {android + "state_" + state: "true"})
            self.assertEqual(item.find("shape/corners").get(android + "radius"), "8dp")
            self.assertIn("state_" + state, replacement)
        self.assertEqual(tree[-1].get(android + "drawable"), "@android:color/transparent")

    def test_tablet_canvas(self):
        style = ("PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
                 "VM only: Launcher3 tablet Canvas with matched ART\n")
        self.assertEqual(read(style + log())[1], "tablet-canvas")
        for invalid in (style + style + log(), style + log(driver="swizzle"),
                        style + "VM only: verified static startup layout\n" + log(),
                        style + "VM only: Launcher3 tablet software shadows with matched ART\n" + log(),
                        style + "VM only: Launcher3 tablet style with matched ART\n" + log()):
            with self.assertRaises(ValueError):
                read(invalid)
        theme = runpy.run_path(str(Path(__file__).with_name("h4-tablet-style.py")))
        cpu, canvas = theme["CPU_FILES"], theme["CANVAS_FILES"]
        self.assertEqual({ext for ext in cpu if cpu[ext] != canvas[ext]}, {".apk"})
        self.assertNotEqual(theme["CPU_SYSTEM"], theme["CANVAS_SYSTEM"])
        with self.assertRaises(ValueError):
            theme["base"]["canvas_manifest"](bytes(15284) + bytes.fromhex(
                "9a000000 1f000000 ffffffff 08000012 ffffffff"))
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                theme["canvas_inventory"](Path(tmp))

    def test_classic_shortcut_gestures(self):
        evidence = ["PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
                    "VM only: Launcher3 tablet Canvas with matched ART", "VM classic Z2 touch required",
                    "VM only: Z2 Gen2 packet checks enabled", "VM direct shortcuts required",
                    "VM only: verified static startup layout", "VM fallback confirmation required"]
        lines = evidence + log(24.1).splitlines()
        i = lines.index("51.0s observed system log retention verified")
        lines[i:i] = ["50.5s observed fallback overlay enabled"]
        lines.insert(lines.index("24.1s observed AR24 launcher frame"), "10.2s observed classic Z2 attached")
        i = lines.index("VM H4 app drawer and Home verified")
        shortcuts = []
        for label, x, y in (("Settings", 277, 391), ("Files", 221, 391),
                            ("Clock", 57, 44), ("Search", 249, 44)):
            for name, u, v, t in (("tap", x, y, 8), ("home", 302, 498, 4)):
                values = dict(x=u, y=v, hold_ms=65.1, duration_s=t, first_commit_ms=120.1,
                              frames=5, match_ms=875, swipe_to=None)
                shortcuts.append("VM shortcut " + name + label + " " + json.dumps(values))
        lines[i:i] = shortcuts + ["VM direct shortcuts verified", "VM classic Z2 swipe verified"]
        parts = "\n".join(lines).split('"hold_ms"')
        text = parts[0] + "".join(f'"input_since_boot_ms": {25000+j*10000}, "hold_ms"' + part
                                  for j, part in enumerate(parts[1:]))
        zoom = ("VM pinch header required\n" + text).replace(
            "VM app apps ", "VM pinch header enlarged\nVM pinch header restored\nVM app apps ")
        self.assertIn("pinch", app["classic_shortcuts"](zoom)["profile"])
        for phase in ("required", "enlarged", "restored"):
            marker = "VM pinch header " + phase + "\n"
            for change in ("", marker * 2):
                with self.assertRaises(ValueError):
                    app["classic_shortcuts"](zoom.replace(marker, change))
        no_anim = ("VM animator setting check required\n"
                   "VM only: software Canvas apps Settings and DocumentsUI\n" + text).replace(
            "24.1s observed AR24 launcher frame", "24.0s observed animator duration scale verified zero\n"
            "24.1s observed AR24 launcher frame")
        self.assertEqual(app["classic_shortcuts"](no_anim)["profile"],
                         "tablet-canvas-apps-z2-gen2-animator-zero-shortcuts")
        with_pinch = ("VM pinch header required\n" + no_anim).replace(
            "VM app apps ", "VM pinch header enlarged\nVM pinch header restored\nVM app apps ")
        self.assertEqual(app["classic_shortcuts"](with_pinch)["profile"],
                         "tablet-canvas-apps-z2-gen2-pinch-animator-zero-shortcuts")
        marker = "VM reduced motion Home field, row and dock required\n"
        services = ("VM startup services required\nVM Launcher3 input focus required\n" + marker +
                    no_anim.replace("8.0s observed boot completed",
                                    "7.9s observed main and system 16 MiB verified\n8.0s observed boot completed")
                    .replace("24.0s observed animator duration scale verified zero",
                                    "Android bootanim exited normally after 12.832000 s\n"
                                    "20.0s observed boot animation finished\n"
                                    "Android SystemUI StartServices 531 ms\n"
                                    "22.0s observed SystemUI services ready\n"
                                    "23.5s observed Zygote and SurfaceFlinger running\n"
                                    "24.0s observed animator duration scale verified zero")
                    .replace("41.0s observed display pacing verified",
                             "24.6s observed Launcher3 input focus\n41.0s observed display pacing verified")
                    .replace("VM H4 app drawer and Home verified",
                             "VM H4 app drawer and Home verified\nVM SystemUI startup record rechecked after navigation"))
        services = services.replace("All milestones observed by 24.100s", "All milestones observed by 24.600s")
        full = app["classic_shortcuts"](services)
        request = "VM window and transition readback required\n"
        observed = "24.0s observed animator window and transition verified zero\n"
        measured = request + services.replace("24.0s observed animator duration",
                                              observed + "24.0s observed animator duration")
        self.assertTrue(app["classic_shortcuts"](measured)["window_and_transition_zero"])
        for stamp in ("7.0", "24.2"):
            with self.assertRaises(ValueError):
                app["classic_shortcuts"](measured.replace(observed, observed.replace("24.0", stamp)))
        self.assertTrue(full["startup_evidence_complete"])
        self.assertTrue(full["under_30_seconds"])
        self.assertTrue(full["verified_startup_under_30_seconds"])
        self.assertEqual(full["startup_margin_ms"], 4500)
        self.assertEqual(full["first_swipe_intervals_ms"],
                         dict(home_to_focus_observation=500, focus_observation_to_swipe=400,
                              swipe_to_drawer=500))
        boundary = app["classic_shortcuts"](services.replace(": 25000,", ": 29500,"))
        self.assertTrue(boundary["startup_evidence_complete"])
        self.assertEqual(boundary["startup_margin_ms"], 0)
        self.assertFalse(boundary["under_30_seconds"])
        self.assertFalse(boundary["verified_startup_under_30_seconds"])
        stats = full["startup_services"]
        self.assertEqual(stats["input_focus_s"], 24.6)
        self.assertEqual(stats["systemui_start_services_ms"], 531)
        for invalid in (services.replace("7.9s observed main and system 16 MiB verified\n", ""),
                        services.replace("24.6s observed Launcher3 input focus\n", ""),
                        services.replace("VM Launcher3 input focus required\n", ""),
                        services.replace("24.6s observed", "25.1s observed").replace(
                            "All milestones observed by 24.600s", "All milestones observed by 25.100s")):
            with self.assertRaises(ValueError):
                app["classic_shortcuts"](invalid)
        for data in (no_anim, with_pinch):
            self.assertIn("-regions-", app["classic_shortcuts"](marker + data)["profile"])
            with self.assertRaises(ValueError):
                app["classic_shortcuts"](marker * 2 + data)
        with self.assertRaises(ValueError):
            app["classic_shortcuts"](marker + text)
        late = no_anim.replace("24.0s observed animator duration scale verified zero\n", "").replace(
            "41.0s observed display", "24.3s observed animator duration scale verified zero\n41.0s observed display")
        with self.assertRaisesRegex(ValueError, "outside startup"):
            app["classic_shortcuts"](late)
        for missing in ("VM animator setting check required\n",
                        "24.0s observed animator duration scale verified zero\n"):
            with self.assertRaises(ValueError):
                app["classic_shortcuts"](no_anim.replace(missing, ""))
        result = app["classic_shortcuts"](text)
        self.assertEqual(result["drawer_open_s"], 25.5)
        self.assertFalse(result["startup_evidence_complete"])
        self.assertIsNone(result["startup_margin_ms"])
        self.assertFalse(result["verified_startup_under_30_seconds"])
        self.assertTrue(result["under_30_seconds"])
        self.assertEqual(len(result["actions_ms"]), 22)
        self.assertFalse(app["classic_shortcuts"](text.replace(": 25000,", ": 29500,"))["under_30_seconds"])
        with self.assertRaises(ValueError):
            read(text)
        for bad in (text.replace("tapClock", "tapFiles"), text.replace(": 235000,", ": 25000,"),
                    text.replace(evidence[3], ""), text.replace("VM classic Z2 swipe verified", "")):
            with self.assertRaises(ValueError):
                app["classic_shortcuts"](bad)

    def test_app_canvas_profile(self):
        style = ("PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
                 "VM only: Launcher3 tablet Canvas with matched ART\n")
        static = ("VM only: verified static startup layout\nVM fallback confirmation required\n"
                  "103.0s observed fallback overlay enabled\n")
        marker = "VM only: software Canvas apps Settings and DocumentsUI\n"
        retained = "51.0s observed system log retention verified\n"
        complete = style + marker + log().replace(retained, retained + static)
        self.assertEqual(read(complete)[1], "tablet-canvas-apps")
        for wrong in (complete.replace(marker, marker * 2), complete.replace(static, ""),
                      complete.replace(marker, marker.replace(" and DocumentsUI", "")),
                      complete.replace(style, ""), complete.replace("tablet Canvas", "tablet style")):
            with self.assertRaises(ValueError):
                read(wrong)
        apps = runpy.run_path(str(Path(__file__).with_name("h4-app-canvas.py")))
        for name in apps["pins"]:
            with self.assertRaises(ValueError):
                apps["manifest"](name, bytes(358660))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                apps["inventory"](folder)
            for name in apps["pins"]:
                (folder / (name + ".apk")).write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                apps["inventory"](folder)

    def test_canvas_packaging_requires_a_complete_series(self):
        pack = runpy.run_path(str(Path(__file__).with_name("pack-h4-canvas.py")))
        validate = pack["verified_runs"]
        style = ("PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
                 "VM only: Launcher3 tablet Canvas with matched ART\n")
        static = ("VM only: verified static startup layout\nVM fallback confirmation required\n"
                  "103.0s observed fallback overlay enabled\n")

        def trial(i, extra="", start=27000, late=None):
            parts = log(25.0, late=late).replace("guest1", f"guest{i}").split('"hold_ms"')
            timed = parts[0] + "".join(f'"input_since_boot_ms": {start+j*10000}, "hold_ms"' + part
                                       for j, part in enumerate(parts[1:]))
            return style + timed.replace("51.0s observed system log retention verified\n",
                                         "51.0s observed system log retention verified\n" + extra)

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            paths = [root / f"guest-{i}.log" for i in range(1, 4)]
            for i, path in enumerate(paths, 1):
                path.write_text(trial(i))
            self.assertEqual(pack["series"](root), paths)
            self.assertEqual(len(validate(paths)), 3)
            with self.assertRaises(ValueError):
                validate(paths, static=True, app_canvas=True)
            self.assertNotIn("guest1", json.dumps(validate(paths)))
            with self.assertRaises(ValueError):
                validate(paths[:2])
            for invalid in (trial(1), trial(2, static), trial(2, start=29500), trial(2, late="files2"),
                            trial(2).replace("input_since_boot_ms", "old")):
                paths[1].write_text(invalid)
                with self.assertRaises(ValueError):
                    validate(paths)
            for i, path in enumerate(paths, 1):
                path.write_text(trial(i, static))
            self.assertEqual(len(validate(paths, static=True)), 3)
            with self.assertRaises(ValueError):
                validate(paths)
            marker = "VM only: software Canvas apps Settings and DocumentsUI\n"
            paths[0].write_text(marker + trial(1, static))
            with self.assertRaises(ValueError):
                validate(paths, static=True, app_canvas=True)
            for i, path in enumerate(paths, 1):
                path.write_text(marker + trial(i, static))
            self.assertEqual(len(validate(paths, static=True, app_canvas=True)), 3)
            with self.assertRaises(ValueError):
                validate(paths, static=True)
            with self.assertRaises(ValueError):
                validate(paths, app_canvas=True)
            paths[1].unlink()
            with self.assertRaises(ValueError):
                pack["series"](root)

    def test_tablet_cpu_icons(self):
        style = ("PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
                 "VM only: Launcher3 tablet software shadows with matched ART\n")
        self.assertEqual(read(style + log())[1], "tablet-cpu-icons")
        for evidence in (style + log(driver="swizzle"), style + style + log(),
                         style + "VM only: verified static startup layout\n" + log(),
                         style + "VM only: Launcher3 tablet style with matched ART\n" + log(),
                         style + "VM only: verified tablet style geometry pairing\n" + log(driver="swizzle")):
            with self.assertRaises(ValueError):
                read(evidence)
        theme = runpy.run_path(str(Path(__file__).with_name("h4-tablet-style.py")))
        with self.assertRaises(ValueError):
            theme["base"]["software_shadow"](b"wrong", dot=True)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                theme["cpu_inventory"](Path(tmp))

    def test_tablet_static_progress(self):
        style = ("PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
                 "VM only: Launcher3 tablet style with matched ART\n")
        overlay = ("VM only: verified static startup layout\n",
                   "VM fallback confirmation required\n", "103.0s observed fallback overlay enabled\n")
        complete = "".join(overlay)
        def trial(evidence, profile=style, driver="packaged"):
            return profile + log(driver=driver).replace("51.0s observed system log retention verified\n",
                                                       "51.0s observed system log retention verified\n" + evidence)
        self.assertEqual(read(trial(complete))[1], "tablet-static")
        for piece in overlay:
            for evidence in (complete.replace(piece, ""), complete + piece):
                with self.assertRaises(ValueError):
                    read(trial(evidence))
        for invalid in (trial(complete, ""), trial(complete, driver="swizzle"),
                        trial(complete + "106.0s observed fallback overlay failed\n")):
            with self.assertRaises(ValueError):
                read(invalid)
        stage = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "layout.apk"
            path.write_bytes(b"unverified")
            link = Path(tmp) / "linked.apk"
            link.symlink_to(path)
            for invalid in (tmp, path, link, Path(tmp) / "missing.apk"):
                with self.assertRaises(ValueError):
                    stage["static_progress_apk"](invalid)

    def test_style_is_separate(self):
        marker = "VM only: Launcher3 tablet style with matched ART\n"
        stage = "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n"
        candidate = stage + marker
        self.assertEqual(read(candidate + log())[1], "tablet-style")
        for bad in (marker + log(), marker + candidate + log(), candidate + log(driver="swizzle"),
                    candidate + "VM only: Launcher3 software white shadow with matched ART\n" + log(),
                    candidate + "VM system server image speed\n" + log(),
                    candidate + stage + log(), candidate.replace("tablet", "other") + log()):
            with self.assertRaises(ValueError):
                read(bad)
        theme = runpy.run_path(str(Path(__file__).with_name("h4-tablet-style.py")))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                theme["inventory"](folder)
            for ext in theme["FILES"]:
                (folder / (theme["NAME"] + ext)).write_bytes(b"invalid")
            with self.assertRaises(ValueError):
                theme["inventory"](folder)

    def test_shadow_inputs_are_pinned(self):
        shadow = runpy.run_path(str(Path(__file__).with_name("h4-launcher-shadow.py")))
        with self.assertRaises(ValueError):
            shadow["software_shadow"](b"unrecognized")
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                shadow["inventory"](folder)
            for ext in shadow["FILES"]:
                (folder / (shadow["NAME"] + ext)).write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                shadow["inventory"](folder)

    def test_system_server_images_and_probe(self):
        plain = log()
        control = "VM system server image speed-profile\n" + plain
        image = ("VM system server image speed\n"
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n")
        self.assertEqual(read(control)[1], "system-server-control")
        self.assertEqual(read(image + plain)[1], "system-server-speed")
        for bad in ("VM system server image speed\n" + plain, image + control, image + image + plain,
                    image + log(driver="swizzle"), image + "VM SF tracing enabled required\n" + plain):
            with self.assertRaises(ValueError):
                read(bad)
        evaluate = app["suite"]["vm"]["evaluate"]
        for level, base in (("speed-profile", control), ("speed", image + plain)):
            request = f"VM diagnostic system server {level} required\n"
            event = f"50.8s observed system server ART {level}\n"
            trace = request + base.replace("51.0s observed", event + "51.0s observed")
            report, status = evaluate(trace)
            self.assertEqual(status, 2)
            self.assertIn("system server ART tracing", report)
            with self.assertRaises(ValueError):
                read(trace)
            for bad in (trace.replace(event, ""), trace.replace(request, ""), request + trace,
                        trace.replace(event, "50.8s observed system server ART failed\n")):
                self.assertEqual(evaluate(bad)[1], 1)

    def test_compositor_pool(self):
        for n in (1, 2):
            request = f"VM SF workers {n} required\n"
            marker = f"50.5s observed SF workers {n}\n"
            trial = request + log(driver="swizzle").replace("51.0s observed", marker + "51.0s observed")
            self.assertEqual(read(trial)[1], f"sf-workers-{n}")
            for bad in (trial.replace(marker, ""), trial.replace(request, ""), request + trial,
                        trial.replace(marker, marker.replace(str(n) + "\n", str(3-n) + "\n")),
                        trial.replace(marker, marker + "50.6s observed SF workers failed\n"),
                        trial.replace(f"workers {n}", "workers 3"),
                        "VM only: two raster clusters\n" + trial,
                        request + log().replace("51.0s observed", marker + "51.0s observed")):
                with self.assertRaises(ValueError):
                    read(bad)

    def test_transaction_tracing(self):
        enabled = log().replace("VM exit scan required", "VM SF tracing enabled required\nVM exit scan required")
        enabled = enabled.replace("51.0s observed", "50.5s observed SF tracing enabled\n51.0s observed")
        self.assertEqual(read(enabled)[1], "sf-control")
        disabled = enabled.replace("SF tracing enabled", "SF tracing disabled")
        stage = ("VM only: SurfaceFlinger transaction tracing disabled in system.img\n"
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n")
        self.assertEqual(read(stage + disabled)[1], "sf-tracing-off")
        for bad in (disabled, stage + enabled, stage + stage + disabled, stage + log(),
                    enabled.replace("observed SF tracing enabled", "observed SF tracing disabled"),
                    enabled.replace("observed SF tracing enabled", "observed SF tracing failed"),
                    enabled.replace("observed SF tracing enabled", "observed unavailable"),
                    enabled.replace("VM SF tracing enabled required", "VM SF tracing unknown required"),
                    stage + disabled.replace("VM SF tracing disabled required", ""),
                    "VM extra ART speed required\n" + stage + disabled):
            with self.assertRaises(ValueError):
                read(bad)

    def test_art_comparison(self):
        baseline = log().replace("VM exit scan required", "VM extra ART verify required\nVM exit scan required")
        baseline = baseline.replace("51.0s observed", "50.5s observed extra ART verify\n51.0s observed")
        self.assertEqual(read(baseline)[1], "verify-control")
        speed = baseline.replace("extra ART verify", "extra ART speed")
        for bad in (speed, baseline.replace("observed extra ART verify", "observed extra ART speed"),
                    baseline.replace("observed extra ART verify", "observed extra ART failed"),
                    baseline.replace("observed extra ART verify", "observed unavailable")):
            with self.assertRaises(ValueError):
                read(bad)
        stage = ("VM only: seven precompiled apps with unchanged VDEX\n"
                 "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest\n")
        self.assertEqual(read(stage + speed)[1], "precompiled")
        with self.assertRaises(ValueError):
            read(stage + baseline)

    def test_profiles(self):
        for driver in ("packaged", "swizzle", "two-clusters"):
            _, label, home, row = read(log(driver=driver))
            self.assertEqual((label, home, len(row)), (driver, 29.8, 14))
        with self.assertRaises(ValueError):
            app["suite"]["one"](log())

    def test_inconsistent_evidence(self):
        for before, after in (("VM Files fileexit2", "VM Files files2"),
                              ("VM exit scan finished", ""),
                              ("VM primary plane preview enabled", ""),
                              ("VM Settings ART confirmation required", ""),
                              ("display pacing verified", "display pacing failed"),
                              ("activity time Launcher3 5100", "activity time Launcher3 9500"),
                              ('"x": 118', '"x": 119'), ('"hold_ms": 66.1', '"hold_ms": 5.0'),
                              ('"match_ms": 500.0', '"match_ms": 23.9'),
                              ('"match_ms": 500.0', '"match_ms": 10000'),
                              ('"match_ms": 500.0', '"match_ms": NaN'),
                              ("Under 30s.", "30s target missed.")):
            with self.subTest(before=before), self.assertRaises(ValueError):
                read(log().replace(before, after, 1))
        for extra in (app["converted"], app["conversion"][0], "VM only: two raster clusters",
                      "VM direct shortcuts required", "VM fallback confirmation required", "VM diagnostic Looper trace required",
                      "VM only: normal nice level requested for SF software workers"):
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                read(extra + "\n" + log())

    def test_startup_intervals(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.log", Path(d) / "b.log"
            a.write_text(log())
            b.write_text(log(31.8).replace("guest1", "guest2").replace("5100 ms", "7300 ms"))
            output = io.StringIO()
            with redirect_stdout(output):
                self.assertEqual(app["summarize"]([a, b]), 1)
            boot, activity, _, _ = app["startup"](log())
            self.assertIn(f"boot completed to Home median {30.8-boot:.3f}s", output.getvalue())
            self.assertIn(f"display log to frame median {30.8-activity:.3f}s", output.getvalue())
            self.assertIn("Android Launcher3 duration median 6.200s range 5.100..7.300s", output.getvalue())

    def test_count_late_and_duplicate(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "guest.log"
            output = io.StringIO()
            with redirect_stdout(output):
                for text, code in ((log(), 0), (log(30.0), 1), (log(late="files2"), 1)):
                    path.write_text(text)
                    self.assertEqual(app["summarize"]([path]), code)
                with self.assertRaisesRegex(ValueError, "Duplicate guest"):
                    app["summarize"]([path, path])
            self.assertIn("files2 0/1 incomplete", output.getvalue())


if __name__ == "__main__":
    unittest.main()
