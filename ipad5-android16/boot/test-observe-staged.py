"""Regression tests for cold-entry observation and the timed Orchard return."""
import runpy
from pathlib import Path
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
import io
import tempfile
import struct

HERE = Path(__file__).parent
observer = runpy.run_path(str(HERE / "observe-staged.py"))
decoder = runpy.run_path(str(HERE / "read-vm-logd.py"))


def event(tag, message, seq=1997):
    data = b"\x04" + tag + b"\x00" + message + b"\x00"
    return decoder["HEADER"].pack(1000, 551, 551, seq, 220, 1000, len(data)) + data


class StartupTests(unittest.TestCase):
    def test_tap_result_during_navigation(self):
        seen = set()
        observe = observer["navigation_evidence"]
        with redirect_stdout(io.StringIO()) as out:
            observe(b"init failed writing J72VM-tap-decoded\0", seen, 39, False)
            observe(b"\xff\xff?J72VM-tap-decoded\0", seen, 61, False)
            observe(b"\xff\xff?J72VM-tap-decoded\0", seen, 64, False)
            observe(b"\xff\xff?J72VM-tap-error\0", seen, 65, False)
        self.assertEqual(out.getvalue().splitlines(), [
            "61.000s observed tap decoded", "65.000s observed tap failed"])

    def test_navigation_evidence_survives_ring_wrap_and_does_not_mask_error(self):
        observe = observer["navigation_evidence"]
        swipe = b"J72VM classic Z2 tracked upward swipe and release"
        ok = b"\xff\xff?J72VM-display-60hz\0"
        fail = b"\xff\xff?J72VM-display-error\0"
        seen = set()
        with redirect_stdout(io.StringIO()) as out:
            observe(swipe, seen, 33, True)
            observe(swipe + ok, seen, 47, True)
            observe(swipe + ok, seen, 82, True)
            observe(b"overwritten", seen, 184, True)
            observe(fail, seen, 185, True)
        self.assertEqual(out.getvalue().splitlines(), [
            "VM classic Z2 swipe verified",
            "47.000s observed display pacing verified",
            "185.000s observed display pacing failed"])
        self.assertIn("display pacing failed", seen)

    def test_navigation_retains_both_startup_checks_before_tour(self):
        observe = observer["navigation_evidence"]
        verified = b"\xff\xff?J72VM-settings-prebuilt\0\xff\xff?J72VM-fallback-enabled\0"
        seen = set()
        with redirect_stdout(io.StringIO()) as out:
            observe(verified, seen, 76, False)
            observe(verified, seen, 128, False)
            observe(b"overwritten", seen, 229, False)
            observe(b"\xff\xff?J72VM-fallback-error\0", seen, 230, False)
        self.assertEqual(set(out.getvalue().splitlines()), {
            "76.000s observed Settings ART verified",
            "76.000s observed fallback overlay enabled",
            "230.000s observed fallback overlay failed"})
        self.assertEqual(len(out.getvalue().splitlines()), 3)

    def test_motion_during_home_scan_and_late_failure(self):
        observe = observer["motion_evidence"]
        seen = {"boot completed"}
        confirmed = b"\xff\xff?J72VM-animator-zero\0"
        failed = b"\xff\xff?J72VM-animator-error\0"
        with redirect_stdout(io.StringIO()) as out:
            observe(confirmed[3:], seen, 20)
            observe(confirmed[:-1], seen, 21)
            observe(confirmed, seen, 22)
            observe(confirmed, seen, 23)
            observer["navigation_evidence"](confirmed + failed, seen, 38, False)
        self.assertEqual(out.getvalue().splitlines(), [
            "22.000s observed animator duration scale verified zero",
            "38.000s observed animator setting failed"])

    def test_cache_mode_needs_exact_marker(self):
        for state in (b"true", b"false"):
            marker = b"\xff\xff?J72VM-layer-cache-" + state + b"\0"
            self.assertEqual(list(observer["property_events"](marker)),
                             ["SF layer cache " + state.decode()])
            for bad in (marker[3:], marker[:-1], marker[:-1] + b"-changed\0"):
                self.assertEqual(list(observer["property_events"](bad)), [])

    def test_separate_scale_evidence(self):
        mark = b"\xff\xff?J72VM-scales-zero\0"
        observe = observer["motion_evidence"]
        seen = set()
        with redirect_stdout(io.StringIO()):
            observe(mark[:-1], seen, 20)
            observe(mark[3:], seen, 21)
            self.assertEqual(seen, set())
            observe(mark, seen, 22)
            self.assertEqual(seen, {"animator window and transition verified zero"})

    def test_runtime_trigger_after_boot_snapshot(self):
        observe = observer["recheck_runtime"]
        seen = {"boot completed"}
        marker = b"J72VM-runtime-running"
        with redirect_stdout(io.StringIO()) as out:
            observe(marker + b"\0", seen, 22)
            observe(b"\xff\xff?" + marker, seen, 23)
            observe(b"\xff\xff?" + marker + b"\0", seen, 24)
            observe(b"\xff\xff?" + marker + b"\0", seen, 25)
        self.assertEqual(out.getvalue(), "24.000s observed Zygote and SurfaceFlinger running\n")

    def test_navigation_evidence_rejects_partial_pacing_and_unrequested_touch(self):
        seen = set()
        with redirect_stdout(io.StringIO()) as out:
            observer["navigation_evidence"](
                b"J72VM classic Z2 tracked upward swipe and release\xff\xff?J72VM-display-60hz",
                seen, 41, False)
        self.assertFalse(seen)
        self.assertFalse(out.getvalue())

    def test_server_status(self):
        parse = observer["property_events"]
        for token, result in (("speed", "speed"), ("speed-profile", "speed-profile"), ("error", "failed")):
            data = b"J72VM-server-" + token.encode()
            self.assertEqual(list(parse(data + b"\0")), [])
            self.assertEqual(list(parse(b"\xff\xff?" + data + b"\0")), ["system server ART " + result])

    def test_compositor_worker_markers(self):
        parse = observer["property_events"]
        for token, result in (("1", "1"), ("2", "2"), ("error", "failed")):
            data = b"J72VM-sf-workers-" + token.encode()
            self.assertEqual(list(parse(b"failed write " + data + b"\0")), [])
            self.assertEqual(list(parse(b"\xff\xff?" + data + b"0\0")), [])
            self.assertEqual(list(parse(b"\xff\xff?" + data + b"\0")), ["SF workers " + result])

    def test_compositor_markers(self):
        parse = observer["property_events"]
        for state, result in (("enabled", "enabled"), ("disabled", "disabled"), ("error", "failed")):
            marker = b"J72VM-sf-trace-" + state.encode() + b"\0"
            self.assertEqual(list(parse(b"failed write " + marker)), [])
            self.assertEqual(list(parse(b"\xff\xff?" + marker)), ["SF tracing " + result])

    def test_service_triggers_require_kernel_records(self):
        parse = observer["property_events"]
        marker = b"J72VM-runtime-running"
        self.assertEqual(list(parse(b"failed to write " + marker + b"\0")), [])
        self.assertEqual(list(parse(b"\xff\xff?" + marker + b" extra\0")), [])
        self.assertEqual(list(parse(b"\xff\xff?" + marker + b"\0")), ["Zygote and SurfaceFlinger running"])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-retention-both-16m\0")),
                         ["system log retention verified", "main and system 16 MiB verified"])

    def test_boot_animation_exit(self):
        parse = observer["boot_animation"]
        record = (b"\xff\xff?init: Service 'bootanim' (pid 631) exited with status 0 "
                  b"oneshot service took 12.832000 seconds in background\n")
        self.assertEqual(parse(record), "12.832000")
        self.assertIsNone(parse(record[1:]))
        for bad in (record * 2, record[:-1], record.replace(b"status 0", b"status 1"),
                    record.replace(b"631", b"0"), record.replace(b"12.832", b"0.000"),
                    b"avc: denied { read } for property=init.svc.bootanim pid=0\n" + record):
            with self.assertRaises(ValueError):
                parse(bad)

    def test_animation_exit_during_home_scan(self):
        record = (b"\xff\xff?init: Service 'bootanim' (pid 815) exited with status 0 "
                  b"oneshot service took 12.475000 seconds in background\n")
        seen = {"boot completed", "Zygote and SurfaceFlinger running"}
        with redirect_stdout(io.StringIO()) as out:
            observer["animation_evidence"](b"", seen, 20.5)
            self.assertNotIn("boot animation finished", seen)
            observer["recheck_runtime"](record, seen, 24.1)
            observer["recheck_runtime"](record, seen, 24.4)
        self.assertEqual(out.getvalue(), "Android bootanim exited normally after 12.475000 s\n"
                         "24.100s observed boot animation finished\n")
        with self.assertRaises(ValueError):
            observer["recheck_runtime"](record.replace(b"status 0", b"status 1"), seen, 24.5)

    def test_retention_markers(self):
        parse = observer["property_events"]
        self.assertEqual(list(parse(b"failed write J72VM-retention-4m\0")), [])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-retention-4m\0")), ["system log retention verified"])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-retention-error\0")), ["system log retention failed"])

    def test_fallback_markers(self):
        parse = observer["property_events"]
        self.assertEqual(list(parse(b"failed write J72VM-fallback-enabled\0")), [])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-fallback-enabled\0")), ["fallback overlay enabled"])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-fallback-error\0")), ["fallback overlay failed"])

    def test_art_status_markers(self):
        parse = observer["property_events"]
        self.assertEqual(list(parse(b"failed write J72VM-settings-prebuilt\0")), [])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-settings-prebuilt\0")), ["Settings ART verified"])
        self.assertEqual(list(parse(b"\xff\xff?J72VM-settings-art-error\0")), ["Settings ART failed"])

    @unittest.skipUnless(Path("/dev/shm").is_dir(), "Linux shared RAM")
    def test_sparse_boot_banner(self):
        import mmap
        import os
        find = observer["find_boot_log"]
        start = observer["START"]
        with tempfile.TemporaryFile(dir="/dev/shm") as f:
            fd = f.fileno()
            f.truncate(16 << 20)
            os.pwrite(fd, b"kernel", 0)
            with mmap.mmap(fd, 0, access=mmap.ACCESS_READ) as ram:
                blocks = os.fstat(fd).st_blocks
                self.assertEqual(find(ram, False, fd=fd), -1)
                self.assertEqual(os.fstat(fd).st_blocks, blocks)
                os.pwrite(fd, start + b" old boot", 1 << 20)
                self.assertEqual(find(ram, False, fd=fd), -1)
                pos = (14 << 20) - 3
                os.pwrite(fd, start + b" rdinit=/j72t-preinit", pos)
                self.assertEqual(find(ram, False, fd=fd), pos)
                self.assertLess(os.fstat(fd).st_blocks * 512, 2 << 20)
                self.assertEqual(find(ram, False), pos)

    def test_boot_banner_seek_fallback(self):
        import errno
        import os
        banner = observer["START"] + b" rdinit=/j72t-preinit"
        find = observer["find_boot_log"]
        with patch.object(os, "lseek", side_effect=OSError(errno.EINVAL, "unsupported")):
            self.assertEqual(find(banner, False, fd=7), 0)
        if hasattr(os, "SEEK_DATA"):
            with patch.object(os, "lseek", side_effect=OSError(errno.EIO, "I/O error")):
                with self.assertRaises(OSError):
                    find(banner, False, fd=7)

    def test_expanded_init_log_skips_bootstrap_ring(self):
        start = observer["START"]
        find = observer["find_boot_log"]
        first = start + b"Kernel command line: rdinit=/j72t-preinit log_buf_len=512K printk.devkmsg=on\0"
        live = first + b"printk: early log buf free: 124200(95%)\0"
        self.assertEqual(find(first, False, True), -1)
        self.assertEqual(find(first + live, False, True), len(first))
        self.assertEqual(find(live.replace(b"512K", b"128K"), False, True), -1)
        self.assertEqual(find(first + live, False), 0)

    def test_distinct_kernel_rings_after_switch(self):
        start = observer["START"]
        find = observer["find_boot_log"]
        android = start + b"Kernel command line: root=PARTUUID=a rdinit=/j72t-preinit\0"
        orchard = start + b"Kernel command line: root=PARTUUID=b rw rootwait\0Run /init as init process"
        sender = start + b"Kernel command line: j72t-vm-switch\0Run /init as init process"
        for order in ((sender, android, orchard), (orchard, sender, android)):
            for gap in (b"\0", bytes(524288)):
                ram = gap.join(order)
                self.assertEqual(find(ram, False), ram.index(android))
                self.assertEqual(find(ram, True), ram.index(orchard))
        self.assertEqual(find(sender + android, True), -1)
        self.assertEqual(find(orchard + sender, False), -1)

    def test_renderer_without_device(self):
        msg = b"init: Could not find any physical devices, bailing"
        rows = list(decoder["records"](event(b"RenderEngine", msg)))
        self.assertEqual([r[-1] for r in rows], [repr(msg.decode())])
        self.assertFalse(observer["renderer_started"](rows))
        self.assertFalse(list(decoder["records"](event(b"RenderEngine", msg + b" other"))))

    def test_home_request_and_timeout_are_not_display(self):
        request = event(b"ActivityTaskManager", b"START u0 {cat=[android.intent.category.HOME] "
                        b"cmp=com.android.launcher3/.uioverrides.QuickstepLauncher}")
        pause = event(b"ActivityTaskManager", b"Activity pause timeout for ActivityRecord{abc "
                      b"u0 com.android.launcher3/.uioverrides.QuickstepLauncher t4}", 1998)
        self.assertEqual(list(observer["ui_events"](decoder["records"](request + pause))),
                         ["Launcher3 home requested", "Launcher3 pause timeout"])

    def test_cold_entry(self):
        wanted = observer["milestones"](True, True)
        self.assertTrue({"boot completed", "SurfaceFlinger", "SELinux enforcing",
                         "virtual display", "first stage", "second stage"} <= wanted)
        self.assertFalse({"Orchard kernel", "Orchard init"} & wanted)
        args = b"Kernel command line: root=PARTUUID=fixture ro rootflags=noload " \
               b"rdinit=/j72t-preinit androidboot.hardware=j72t"
        self.assertIn(dict(observer["EVENTS"])["Android kernel"], args)
        self.assertNotIn(dict(observer["EVENTS"])["boot completed"], args)
        self.assertFalse(observer["orchard_log"](args + b" nr_cpus=1 j72t_return=300"))
        self.assertTrue(observer["orchard_log"](b"Kernel command line: root=PARTUUID=fixture rw rootwait"))

    def test_early_driver_return_does_not_pass_storage_injection(self):
        profile = "--vm-dual-service-failure"
        wanted = observer["milestones"](False, True, profile)
        events = dict(observer["EVENTS"])
        self.assertTrue({"failed data attachment", "virtual display", "return announcement",
                         "Orchard init"} <= wanted)
        self.assertNotIn("failed storage drivers", wanted)
        self.assertNotIn(events["failed data attachment"], events["failed storage drivers"])

    def test_return_does_not_prove_android_completion(self):
        wanted = observer["milestones"](False, False)
        self.assertTrue({"Orchard kernel", "Orchard init"} <= wanted)
        self.assertFalse({"boot completed", "virtual display"} & wanted)

    def test_expiry_after_printk_overwrites_android_banner(self):
        profile = "--vm-dual-service-timed"
        markers = dict(observer["EVENTS"])
        wanted = observer["milestones"](False, True, profile)
        start = observer["START"]
        records = b"\0".join(markers[name] for name in wanted
                            if not name.startswith("Orchard") and name != "return requested")
        expired = b"\xff\xff?reboot: " + markers["return requested"] + b"rn\n\0"
        self.assertFalse(observer["service_expired"](expired, -1))
        self.assertFalse(observer["service_expired"](expired, 140000))
        self.assertFalse(observer["service_expired"](expired[3:], 0))
        with tempfile.TemporaryDirectory() as temp:
            ram = Path(temp) / "ram"
            with ram.open("w+b") as stream:
                stream.truncate(2 << 30)
                stream.write(start + records)
            ticks = [0]
            def tick(seconds):
                ticks[0] += 1
                with ram.open("r+b") as stream:
                    if ticks[0] == 2:
                        stream.write(b"x" * len(start))
                    if ticks[0] == 4:
                        stream.seek(4096)
                        stream.write(expired)
                        stream.seek(8192)
                        stream.write(start + markers["Orchard kernel"] + markers["Orchard init"])
            with patch("time.sleep", side_effect=tick), patch("time.monotonic", side_effect=lambda: ticks[0]), redirect_stdout(io.StringIO()):
                observer["observe"](ram, 8, vkms=True, recovery=profile)
            self.assertEqual(ticks[0], 4)

    def test_service_expiry_needs_explicit_deadline(self):
        wanted = observer["milestones"](False, True, "--vm-dual-service-timed")
        self.assertTrue({"two processors", "dual service timer", "armed recovery",
                         "first stage", "second stage", "return requested",
                         "Orchard kernel", "Orchard init"} <= wanted)
        self.assertNotIn("failed data attachment", wanted)

    def test_h4_service_failure_needs_matching_timer_and_cpu_count(self):
        wanted = observer["milestones"](False, True, "--vm-dual-service-failure")
        self.assertTrue({"two processors", "dual service timer", "armed recovery",
                         "failed data attachment", "return announcement",
                         "Orchard kernel", "Orchard init"} <= wanted)
        self.assertFalse({"dual recovery timer", "first stage", "second stage"} & wanted)
        self.assertEqual(dict(observer["EVENTS"])["dual service timer"],
                         b"J72t dual timed trial enabled for 420 seconds")

    def test_injected_failure_requires_evidence_before_orchard(self):
        wanted = observer["milestones"](False, True, "--vm-dual-failure")
        self.assertTrue({"dual recovery timer", "armed recovery", "failed data attachment",
                         "return announcement", "Orchard kernel", "Orchard init"} <= wanted)
        self.assertFalse({"first stage", "second stage", "boot completed"} & wanted)
        timed = observer["milestones"](False, True, "--vm-dual-timed")
        self.assertTrue({"dual recovery timer", "armed recovery", "first stage", "second stage",
                         "Orchard kernel", "Orchard init"} <= timed)
        self.assertNotIn("failed data attachment", timed)
        with self.assertRaises(ValueError):
            observer["milestones"](True, True, "--vm-failure")

    def test_structured_renderer_evidence(self):
        def activity(raw):
            return observer["renderer_started"](decoder["records"](raw, tags=(b"SurfaceFlinger",)))
        sound = event(b"SurfaceFlinger", b"Enter boot animation")
        self.assertTrue(activity(sound))
        self.assertFalse(activity(sound[:-1]))
        self.assertFalse(activity(event(b"BootAnimation", b"Enter boot animation")))
        self.assertFalse(activity(event(b"SurfaceFlinger", b"Failed: Enter boot animation")))
        self.assertFalse(activity(b"SurfaceFlinger\x00Enter boot animation\x00"))

    def test_launcher_is_distinct_from_fallback_and_process(self):
        raw = event(b"ActivityTaskManager", b"Displayed com.android.settings/.FallbackHome for user 0")
        raw += event(b"ActivityManager", b"Start proc 1922:com.android.launcher3/u0a64 for service", seq=1998)
        signals = set(observer["ui_events"](decoder["records"](raw)))
        self.assertEqual(signals, {"temporary fallback screen", "Launcher3 process"})
        displayed = event(b"ActivityTaskManager", b"Displayed com.android.launcher3/.Launcher for user 0")
        self.assertEqual(list(observer["ui_events"](decoder["records"](displayed))),
                         ["Launcher3 activity displayed"])

    def test_sleep_wake_and_launcher_timeout_do_not_confirm_home(self):
        raw = event(b"PowerManagerService", b"Going to sleep due to timeout (uid 1000)")
        raw += event(b"PowerManagerService", b"Waking up from Asleep (uid=1000)", seq=1998)
        raw += event(b"ActivityTaskManager", b"Activity stop timeout for ActivityRecord{0 u0 com.android.launcher3/.Launcher}", seq=1999)
        raw += event(b"WindowManager", b"Timeout waiting for drawn: undrawn=[Window{123 u0 NotificationShade}]", seq=2000)
        tags = (b"PowerManagerService", b"ActivityTaskManager", b"WindowManager")
        self.assertEqual(set(observer["ui_events"](decoder["records"](raw, tags=tags))),
                         {"screen sleep timeout", "screen wake requested", "Launcher3 stop timeout",
                          "notification shade draw timeout"})

    def test_native_crash_marker(self):
        raw = event(b"libc", b"Fatal signal 11 (SIGSEGV) in tid 555 (Thread<00>), pid 551 (system_server)")
        fatal = raw[:decoder["HEADER"].size] + b"\x07" + raw[decoder["HEADER"].size+1:]
        faults = decoder["native_faults"]
        self.assertEqual(list(faults(fatal)), ["system_server fatal signal"])
        self.assertEqual(list(decoder["native_crash_processes"](fatal)), [(1000, 551, b"system_server")])
        for bad in (raw, fatal[:-1], fatal.replace(b"pid 551", b"pid 552"), fatal[1:]):
            self.assertFalse(list(faults(bad)))
            self.assertFalse(list(decoder["native_crash_processes"](bad)))
        radio = event(b"libc", b"Fatal signal 6 (SIGABRT) in tid 555 (bt), pid 551 (droid.bluetooth)")
        self.assertEqual(list(faults(radio.replace(b"\x04libc", b"\x07libc"))), ["Bluetooth fatal signal"])

    def test_vm_property_record(self):
        parse = observer["property_events"]
        for token, expected in ((b"J72VM-boot-finished", "boot completed"),
                                (b"J72VM-tap-decoded", "tap decoded"),
                                (b"J72VM-tap-error", "tap failed"),
                                (b"J72VM-surfaceflinger-running", "SurfaceFlinger"),
                                (b"J72VM-sf-no-gl-backpressure", "SF GL backpressure disabled"),
                                (b"J72VM-animator-zero", "animator duration scale verified zero"),
                                (b"J72VM-animator-error", "animator setting failed")):
            self.assertEqual(list(parse(b"\xff\xff?" + token + b"\0")), [expected])
            for prefix, end in ((b"invalid write ", b"\0"), (b"\xff\xff?", b" incomplete\0")):
                self.assertFalse(list(parse(prefix + token + end)))

    def test_window_payload_on_nonadjacent_16k_page(self):
        name = b"com.android.launcher3/.uioverrides.QuickstepLauncher"
        body = decoder["WINDOW_TAG"] + struct.pack("<iBI", 124, 2, len(name)) + name + struct.pack("<Bi", 0, 2159)
        header = decoder["HEADER"].pack
        text = b"\x04ActivityTaskManager\0Displayed " + name + b" for user 0: +2s159ms\0"
        raw = bytearray(49152)
        event = header(1000, 833, 854, 12982, 88, 0, len(body))
        next_record = header(1000, 833, 1320, 12986, 88, 8000000, 93)
        confirmation = header(1000, 833, 854, 12992, 88, 18000000, len(text)) + text
        raw[16384-len(event):16384] = event
        raw[32768:32768+len(body+next_record)] = body+next_record
        raw[300:300+len(confirmation)] = confirmation
        parse = decoder["window_timings"]
        self.assertEqual(list(parse(raw, 32768)), [(name.decode(), 2159)])
        for index in (300, 308, 312, 300+len(confirmation)-5, 16384-len(event), 16384-2,
                      32768+16, 32768+len(body)-4, 32768+len(body)+4):
            bad = bytearray(raw)
            bad[index] ^= 128
            self.assertEqual(list(parse(bad)), [], index)
        raw[-len(event):] = event
        self.assertEqual(list(parse(raw)), [])

    def test_split_launcher_text_requires_independent_binary_display(self):
        check = runpy.run_path(str(HERE / "verify-pvr-full-vm.py"))["split_launcher_record"]
        name = b"com.android.launcher3/.uioverrides.QuickstepLauncher"
        body = (struct.pack("<IBBBiBiBI", 30009, 3, 4, 0, 0, 0, 124, 2, len(name))
                + name + struct.pack("<Bi", 0, 1693))
        msg = b"\x04ActivityTaskManager\0Displayed " + name + b" for user 0: +1s693ms\0"
        header = decoder["HEADER"].pack
        event = header(1000, 838, 859, 12478, 300, 0, len(body)) + body
        text = header(1000, 838, 859, 12490, 300, 10000000, len(msg))
        following = header(10094, 1474, 1654, 12495, 300, 20000000, 49)
        for cut in (12, 18, 20):
            mem = bytearray(65536)
            mem[500:500+len(event)] = event
            mem[16384-cut:16384] = text[:cut]
            tail = text[cut:] + msg + following
            mem[32768:32768+len(tail)] = tail
            pos = 32768 + len(text)-cut
            self.assertEqual(check(mem, pos, msg), (838, 12490, 300, 10000000))
            for index in (500, 504, 508, 512, 500+len(event)-4, 16384-cut, 16384-cut+8,
                          32768, pos-2, pos+30, pos+len(msg)+12):
                bad = bytearray(mem)
                bad[index] ^= 128
                self.assertIsNone(check(bad, pos, msg), (cut, index))
            mem[-cut:] = text[:cut]
            self.assertIsNone(check(mem, pos, msg))

        payload = runpy.run_path(str(HERE / "verify-pvr-full-vm.py"))["split_launcher_payload"]
        for cut in (msg.index(name), msg.index(b"oid.launcher3"), msg.index(b" for user")):
            mem = bytearray(65536)
            mem[500:500+len(event)] = event
            start = 16384 - len(text) - cut
            mem[start:16384] = text + msg[:cut]
            tail = msg[cut:] + following
            mem[32768:32768+len(tail)] = tail
            self.assertEqual(payload(mem), ((838, 12490, 300, 10000000), msg))
            for i in (500, 504, 508, 500+len(event)-4, start, start+4, start+8, start+12,
                      start+28, 16383, 32768, 32768+len(msg)-cut+12):
                bad = bytearray(mem)
                bad[i] ^= 128
                self.assertIsNone(payload(bad), (cut, i))
            mem[49152:49152+len(tail)] = tail
            self.assertIsNone(payload(mem))
            mem[49152:49152+len(tail)] = bytes(len(tail))
            mem[65536-len(text)-cut:65536] = text + msg[:cut]
            self.assertIsNone(payload(mem))

    def test_codec_page_tail_requires_unique_next_entry(self):
        tag = b"J72Codec"
        first = b"[c2.android.vorbis.decoder#12] absent index=0x60010821 descriptors=30"
        second = first.replace(b"60010821", b"5200081c")
        record = event(tag, first, 8456).replace(b"\x04J72", b"\x03J72")
        after = event(tag, second, 8457).replace(b"\x04J72", b"\x03J72")
        cut = record.index(b"r#12")
        raw = bytearray(65536)
        raw[16384-cut:16384] = record[:cut]
        raw[16384:16390] = b"h_\x04\xbc\x92\xe1"
        continuation = record[cut:]+after
        raw[32768:32768+len(continuation)] = continuation
        def reads(data):
            return [r[-1] for r in decoder["text_entries"](data, tag) if r[2] == 8456]
        self.assertEqual(reads(raw), [first])
        self.assertEqual(reads(record+after), [first])
        for delta in (0, 4, 8, 12, 20, 30):
            bad = bytearray(raw)
            bad[32768+len(record)-cut+delta] ^= 1
            self.assertNotIn(first, reads(bad))
        raw[49152:49152+len(continuation)] = continuation
        self.assertNotIn(first, reads(raw))

    def test_binary_display_record(self):
        name = b"com.android.launcher3/.uioverrides.QuickstepLauncher"
        payload = (struct.pack("<IBBBiBiBI", 30009, 3, 4, 0, 0, 0, 124, 2, len(name))
                   + name + struct.pack("<Bi", 0, 9488))
        header = decoder["HEADER"].pack(1000, 709, 710, 555, 88, 0, len(payload))
        parse = decoder["displayed_windows"]
        self.assertEqual(list(parse(header + payload)), [name.decode()])
        self.assertEqual(list(decoder["window_timings"](header + payload)), [(name.decode(), 9488)])
        durations = {}
        with redirect_stdout(io.StringIO()) as log:
            twice = [*observer["scan_windows"](header + payload, decoder, set(), durations),
                     *observer["scan_windows"](header + payload, decoder, set(), durations)]
        self.assertEqual(twice, ["Launcher3 activity displayed"] * 2)
        self.assertEqual(log.getvalue().count("Android activity time Launcher3 9488 ms"), 1)
        # mmap.find rejects an explicit None end, unlike bytes.find.
        import mmap
        with mmap.mmap(-1, len(header + payload)) as ram:
            ram[:] = header + payload
            self.assertEqual(list(parse(ram)), [name.decode()])
        cache = set()
        # Include the tag split across two 16 MiB scan windows.
        chunk = 16 << 20
        raw = bytearray(2 * chunk)
        start = chunk - len(header) - 4
        raw[start:start+len(header+payload)] = header + payload
        self.assertEqual(list(observer["scan_windows"](raw, decoder, cache)),
                         ["Launcher3 activity displayed"])
        self.assertEqual(cache, {0})
        for raw in (header + payload[:-1], header + payload.replace(b"launcher3", b"launcher4"),
                    header + payload.replace(b"9u", b"8u"), header + payload[:-4] + b"\xff"*4,
                    header + payload[:17] + bytes(4) + payload[21:], bytes(len(header)) + payload):
            self.assertEqual(list(parse(raw)), [])

    def test_rescan_adjacent_regions_without_starving_distant_pages(self):
        chunk = 16 << 20
        class VirtualRam:
            def __len__(self):
                return 32 * chunk
        visited = []
        def delayed(mem, offset, end):
            idx = offset // chunk
            visited.append(idx)
            if idx == 31:
                yield "com.android.settings/.FallbackHome"
            if idx == 30 and visited.count(idx) == 2:
                yield "com.android.launcher3/.uioverrides.QuickstepLauncher"
        scan = observer["scan_windows"]
        self.assertEqual(list(scan(VirtualRam(), {"displayed_windows": delayed}, set())),
                         ["temporary fallback screen", "Launcher3 activity displayed"])
        self.assertLess(len(visited), 14)
        visited.clear()
        def elsewhere(mem, offset, end):
            visited.append(offset // chunk)
            return ()
        self.assertFalse(list(scan(VirtualRam(), {"displayed_windows": elsewhere}, {31 * chunk})))
        self.assertEqual(set(visited), set(range(32)))

    def test_sparse_cold_guest_requires_init_completion(self):
        # The command line starts like Orchard's and the renderer PID
        # message is absent, as observed in the long QEMU test.
        log = (observer["START"] + b"\0Kernel command line: root=PARTUUID=fixture ro rootflags=noload "
               b"rdinit=/j72t-preinit androidboot.hardware=j72t\0Run /j72t-preinit as init process\0"
               b"Initialized vkms\0init first stage started!\0enforcing=1 old_enforcing=0\0"
               b"init second stage started!\0")
        # Limit the test decoder to the populated prefix of the sparse fixture.
        def fixture_rows(mem, tags):
            return decoder["records"](mem[:2 << 20], tags=tags)
        with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()) as out, \
             patch("runpy.run_path", return_value={"records": fixture_rows, "displayed_windows": lambda mem: (),
                                                   "native_faults": lambda mem: ()}):
            ram = Path(tmp) / "ram"
            with ram.open("wb") as f:
                f.write(log)
                f.seek(1048576)
                f.write(event(b"SurfaceFlinger", b"Enter boot animation"))
                f.truncate(2 << 30)
            with patch("time.sleep", side_effect=lambda _: None), \
                 patch("time.monotonic", side_effect=range(100)):
                with self.assertRaisesRegex(SystemExit, "Missing milestones: boot completed"):
                    observer["observe"](ram, 12, True, True)
            with ram.open("r+b") as f:
                f.seek(len(log))
                f.write(b"init: processing action (sys.boot_completed=1)")
            observer["observe"](ram, 5, True, True)
            self.assertIn("observed SurfaceFlinger via logd", out.getvalue())
            self.assertIn("observed boot completed", out.getvalue())
            self.assertNotIn("observed Orchard", out.getvalue())
            # A display record may arrive well after the boot-complete action.
            later = event(b"ActivityTaskManager", b"Displayed com.android.launcher3/.Launcher for user 0")
            clock = [0]
            def slow_home(mem, tags):
                raw = event(b"SurfaceFlinger", b"Enter boot animation") if clock[0] == 0 else b""
                if clock[0] >= 300:
                    raw += later
                return decoder["records"](raw, tags=tags)

            def tick(seconds):
                clock[0] += seconds

            with patch("runpy.run_path", return_value={"records": slow_home, "displayed_windows": lambda mem: (),
                                                   "native_faults": lambda mem: ()}), \
                 patch("time.sleep", side_effect=tick), \
                 patch("time.monotonic", side_effect=lambda: clock[0]):
                observer["observe"](ram, 2400, True, True, follow_home=True)
                self.assertEqual(clock[0], 300)
                clock[0] = 0
                observer["observe"](ram, 90, True, True, follow_home=True)
                self.assertEqual(clock[0], 85)
                clock[0] = 0
                with self.assertRaisesRegex(SystemExit, "portrait modeset, two processors"):
                    observer["observe"](ram, 90, True, True, follow_home=True, portrait=True)
                with ram.open("r+b") as f:
                    f.seek(4096)
                    f.write(b"SMP: Total of 2 processors activated.\0J72VM active 1536x2048 by busybox")
                clock[0] = 0
                with self.assertRaisesRegex(SystemExit, "Missing Launcher3 display"):
                    observer["observe"](ram, 90, True, True, follow_home=True, portrait=True)
                clock[0] = 0
                observer["observe"](ram, 2400, True, True, follow_home=True, portrait=True)
                self.assertEqual(clock[0], 300)
            self.assertIn("Launcher3 display remains unconfirmed", out.getvalue())
            self.assertIn("observed Launcher3 activity displayed via logd", out.getvalue())


if __name__ == "__main__":
    unittest.main()
