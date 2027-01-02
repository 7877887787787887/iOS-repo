from contextlib import redirect_stdout
import io
import json
import runpy
import unittest
from pathlib import Path

module = runpy.run_path(str(Path(__file__).with_name("report-j72t-vm.py")))
decoder = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
evaluate = module["evaluate"]
header = "Private guest: test\n" + module["PROFILE"] + "\n"
events = "".join(f"{i}.0s observed {name}\n" for i, name in enumerate(module["REQUIRED"][:-1]))
home = "29.9s observed Launcher3 activity displayed via logd\n"


def entry(msg, tag=b"AndroidRuntime", priority=6, uid=1000, seq=98):
    data = bytes([priority]) + tag + b"\0" + msg + b"\0"
    return decoder["HEADER"].pack(uid, 225, 228, seq, 450, 904, len(data)) + data


class ExitScan(unittest.TestCase):
    run_log = header + "VM exit scan required\n" + events + home
    uptime = entry(b"Boot completed", tag=b"ActivityManager", priority=4)
    crash = b"FATAL EXCEPTION: main\nProcess: com.android.settings, PID: 225\nprivate stack"

    def test_classic_requires_slot_and_swipe_evidence(self):
        flag = "VM classic Z2 touch required\n"
        attached = "0.000s observed classic Z2 attached\n"
        verified = "VM classic Z2 swipe verified\n"
        checks = "VM H4 app drawer and Home verified\n"
        complete = flag + header + attached + events + home + checks + verified
        self.assertEqual(evaluate(complete)[1], 0)
        packet = "VM only: Z2 Gen2 packet checks enabled\n"
        self.assertEqual(evaluate(packet + complete)[1], 0)
        self.assertEqual(evaluate(packet * 2 + complete)[1], 2)
        self.assertEqual(evaluate(packet + header + events + home)[1], 2)
        for part in (flag, attached, checks, verified):
            self.assertEqual(evaluate(complete.replace(part, ""))[1], 2)
        for part in (flag, attached, verified):
            self.assertEqual(evaluate(complete.replace(part, part * 2))[1], 2)
        source = runpy.run_path(str(Path(__file__).with_name("extract-vm-classic.py")))
        with self.assertRaises(ValueError):
            source["extract"](b"/* wrong decoder */")

    def test_shortcuts_need_complete_round_trips(self):
        log = self.run_log + "VM exit scan finished\nVM direct shortcuts required\n"
        lines = []
        for name, x, y in (("Settings", 277, 391), ("Files", 221, 391),
                           ("Clock", 57, 44), ("Search", 249, 44)):
            for prefix, px, py, duration in (("tap", x, y, 8), ("home", 302, 498, 4)):
                data = dict(x=px, y=py, hold_ms=65.8, duration_s=duration, frames=3,
                            swipe_to=None, first_commit_ms=66.0, match_ms=458.1)
                lines.append("VM shortcut " + prefix + name + " " + json.dumps(data) + "\n")
        done = "VM direct shortcuts verified\n"
        complete = "".join(lines)
        for bad in ("", complete, done, "".join(lines[:-1]) + done, complete + done * 2,
                    complete.replace("tapClock", "tapFiles") + done, complete * 2 + done,
                    complete.replace("458.1", "null") + done, complete.replace("277", "222") + done):
            self.assertEqual(evaluate(log + bad)[1], 2)
        self.assertEqual(evaluate(log + complete + done)[1], 0)

    def test_strict_startup_services(self):
        request = "VM startup services required\n"
        probe = ["Android bootanim exited normally after 12.832000 s\n",
                 "19.1s observed Zygote and SurfaceFlinger running\n",
                 "20.0s observed boot animation finished\n",
                 "Android SystemUI StartServices 540 ms\n",
                 "21.4s observed SystemUI services ready\n"]
        recheck = "VM SystemUI startup record rechecked after navigation\n"
        normal = header + request + events + "".join(probe) + home + recheck
        self.assertEqual(evaluate(normal)[1], 0)
        self.assertEqual(module["service_timing"](normal)["systemui_start_services_ms"], 540)
        self.assertIsNone(module["service_timing"](self.run_log))
        missing = normal.replace(probe[0], "").replace(probe[2], "")
        self.assertIn("bootanim normal exit (0 records)", evaluate(missing)[0])
        self.assertIn("boot animation finished (0 records)", evaluate(missing)[0])
        self.assertIn("bootanim normal exit (2 records)", evaluate(normal + probe[0])[0])
        for proof in [request, recheck] + probe:
            for replacement in ("", proof * 2):
                self.assertEqual(evaluate(normal.replace(proof, replacement))[1], 2)
        self.assertEqual(evaluate(normal.replace("540 ms", "26000 ms"))[1], 2)
        self.assertEqual(evaluate(normal.replace(probe[-1], "") + probe[-1].replace("21.4", "30.0"))[1], 1)

    def test_repeated_navigation_requires_each_gesture_and_setting(self):
        log = (self.run_log + "VM exit scan finished\nVM H4 app drawer and Home verified\n"
               "VM animator setting check required\nVM repeated navigation required\n")
        actions = "drawer return drawer2 return2 drawer3 back3 drawer4 return4 drawer5 back5".split()
        rows = "".join("VM touch " + action + " {}\n" for action in actions)
        self.assertEqual(evaluate(log + rows)[1], 2)
        marker = "30.1s observed animator duration scale verified zero\n"
        for invalid in (log + marker * 2, log.replace("VM animator setting check required\n", "") + marker,
                        log + "VM animator setting check required\n" + marker):
            self.assertEqual(evaluate(invalid + rows)[1], 2)
        log += marker
        for invalid in (rows.replace("back3", "return3"), rows + rows, "", rows[:-14]):
            self.assertEqual(evaluate(log + invalid)[1], 2)
        self.assertEqual(evaluate(log + rows)[1], 0)
        self.assertEqual(evaluate(log + rows + "30.2s observed animator setting failed\n")[1], 1)
        request = "VM window and transition readback required\n"
        proof = "30.2s observed animator window and transition verified zero\n"
        self.assertEqual(evaluate(log + rows + request + proof)[1], 0)
        for suffix in (proof, request, request + proof * 2, request * 2 + proof):
            self.assertEqual(evaluate(log + rows + suffix)[1], 2)
        self.assertEqual(evaluate(log.replace(marker, "") + rows + request + proof)[1], 2)

    def test_cpu_trace_excluded_from_timing(self):
        text = self.run_log + "VM exit scan finished\nVM diagnostic CPU trace requested\n"
        message, status = evaluate(text)
        self.assertEqual(status, 2)
        self.assertIn("Diagnostic VM", message)

    def test_display_period_marker(self):
        text = self.run_log + "VM exit scan finished\nVM display pacing check required\n"
        self.assertEqual(evaluate(text)[1], 2)
        text += "37.5s observed display pacing verified\n"
        self.assertEqual(evaluate(text)[1], 0)
        self.assertEqual(evaluate(text + "52.3s observed display pacing failed\n")[1], 1)
        text += "VM diagnostic Looper trace required\nVM Looper scan finished\n"
        self.assertIn("Awaiting", evaluate(text)[0])
        text += "37.8s observed Looper threshold verified\n"
        message, code = evaluate(text)
        self.assertEqual(code, 2)
        self.assertIn("Diagnostic VM", message)

    def test_looper_timings(self):
        body = (b"Slow dispatch took 673ms main app=com.android.launcher3 main=true "
                b"group=top-app h=android.app.ActivityThread$H c=private m=159")
        row = entry(body, tag=b"Looper", priority=5)
        data = row * 2 + row[:-2] + entry(body.replace(b"launcher3", b"unrelated"), tag=b"Looper", priority=5)
        self.assertEqual(list(decoder["slow_dispatch"](data)),
                         [(98, "launcher3", "dispatch", 673, "android.app.ActivityThread$H", 159)])

    def test_worker_samples(self):
        body = b"66.8   0 J72tSFWorker    surfaceflinger"
        def row(msg, seq=1104, uid=2000):
            payload = b"\x04J72VMCPU\0" + msg + b"\n\0"
            return decoder["HEADER"].pack(uid, 555, 555, seq, 105, 1, len(payload)) + payload
        trace = row(body) * 2 + row(body, 1105, 1000) + row(body + b" unexpected")
        trace += row(b"17.5  -4 RenderThread com.android.launcher3", 1107)
        trace += row(b"1.5 0 RenderThread private.application", 1108) + row(body)[:-1]
        self.assertEqual(list(decoder["worker_samples"](trace)),
                         [(1104, "surfaceflinger", "J72tSFWorker", 66.8, 0),
                          (1107, "com.android.launcher3", "RenderThread", 17.5, -4)])

    def test_retention_confirmation(self):
        log = self.run_log + "VM exit scan finished\nVM system log retention required\n"
        self.assertEqual(evaluate(log)[1], 2)
        self.assertEqual(evaluate(log + "43.0s observed temporary fallback screen\n")[1], 2)
        log += "76.0s observed system log retention verified\n"
        self.assertEqual(evaluate(log)[1], 0)
        self.assertEqual(evaluate(log + "77.0s observed system log retention failed\n")[1], 1)

    def test_h4_service_needs_timer_and_recovery(self):
        log = self.run_log + "VM exit scan finished\nVM H4 service timer required\n"
        self.assertEqual(evaluate(log)[1], 2)
        log += "29.91s observed armed recovery\n"
        self.assertEqual(evaluate(log + "29.92s observed dual recovery timer\n")[1], 2)
        log += "29.93s observed dual service timer\n"
        self.assertEqual(evaluate(log)[1], 0)
        with self.assertRaises(ValueError):
            evaluate(log.replace(module["PROFILE"], module["SINGLE"]))

    def test_single_cpu_needs_observed_count(self):
        run = self.run_log + "VM exit scan finished\n"
        log = run.replace(module["PROFILE"], module["SINGLE"])
        self.assertEqual(evaluate(log)[1], 1)
        single = log.replace("two processors", "one processor")
        self.assertEqual(evaluate(single)[1], 0)
        self.assertIn("Single-core", evaluate(single)[0])
        self.assertEqual(evaluate(single.replace("one processor", "unknown"))[1], 2)
        self.assertEqual(evaluate(run.replace("two processors", "one processor"))[1], 1)
        self.assertEqual(evaluate(single + "31.0s observed two processors\n")[1], 1)
        with self.assertRaises(ValueError):
            evaluate(single + module["PROFILE"] + "\n")

    def test_single_cpu_uses_same_frame_target(self):
        run = self.run_log.replace(module["PROFILE"], module["SINGLE"])
        run = run.replace("two processors", "one processor")
        run += "VM exit scan finished\nVM only: J72t ADBE userspace, test\n"
        self.assertEqual(evaluate(run)[1], 2)
        self.assertEqual(evaluate(run + "30.0s observed AR24 launcher frame\n")[1], 1)
        self.assertEqual(evaluate(run + "29.99s observed AR24 launcher frame\n")[1], 0)

    def test_fallback_confirmation(self):
        log = self.run_log + "VM exit scan finished\nVM fallback confirmation required\n"
        self.assertEqual(evaluate(log)[1], 2)
        self.assertEqual(evaluate(log + "43.0s observed temporary fallback screen\n")[1], 2)
        log += "76.0s observed fallback overlay enabled\n"
        self.assertEqual(evaluate(log)[1], 0)
        self.assertEqual(evaluate(log + "77.0s observed fallback overlay failed\n")[1], 1)

    def test_art_confirmation(self):
        log = self.run_log + "VM exit scan finished\nVM Settings ART confirmation required\n"
        self.assertEqual(evaluate(log)[1], 2)
        log += "76.0s observed Settings ART verified\n"
        self.assertEqual(evaluate(log)[1], 0)
        self.assertEqual(evaluate(log + "77.0s observed Settings ART failed\n")[1], 1)

    def test_settings_round_trip(self):
        log = self.run_log + "VM exit scan finished\nVM H4 app drawer and Home required\nVM Settings round trip required\n"
        rows = "".join("VM app " + name + " {}\n" for name in
                       ("apps", "settings", "leave", "apps2", "settings2", "leave2"))
        end = "VM H4 app drawer and Home verified\n"
        for invalid in ("", rows.replace("leave", "settings"), rows + rows):
            self.assertEqual(evaluate(log + invalid + end)[1], 2)
        self.assertEqual(evaluate(log + rows)[1], 2)
        self.assertEqual(evaluate(log + rows + end)[1], 0)

    def test_swipe_round_trips(self):
        log = (self.run_log + "VM exit scan finished\nVM H4 app drawer and Home verified\n"
               "VM drawer swipe test required\n")
        names = "open1 close1 open2 close2 open3 close3".split()
        rows = "".join("VM swipe " + name + " {}\n" for name in names)
        for invalid in ("", rows.replace("close3", "open3"), rows + rows):
            self.assertEqual(evaluate(log + invalid)[1], 2)
        self.assertEqual(evaluate(log + rows)[1], 0)

    def test_navigation_channels(self):
        report = module["navigation"]
        row = ('VM touch return {"x":302,"y":498,"first_commit_ms":170,'
               '"nav_ms":185,"first_ms":801}')
        self.assertIn("170.0 / 185.0 / 800.0", report([row, row.replace("801", "799")])[0])
        self.assertIn("unconfirmed", report([row.replace("185", "null")])[0])
        for bad in (row.replace("185", "160"), row.replace("801", "NaN"),
                    row.replace("302", "268"), row.replace("170", "null")):
            with self.assertRaises(ValueError):
                report([bad])

    def test_presentation_page_split(self):
        page = 16384
        sample = b"frames=48000 request=64498 head=65528 atHead=35840 complete=65928 presented=48000 age=0"
        for tag, following in ((b"J72Present", b"J72Backup"), (b"J72Backup", b"J72Repeat"),
                               (b"J72Backup", b"J72TrackClock")):
            record = entry(sample, tag, 4, 2000, 15)
            after = entry(b"request=64498 complete=65928" if tag == b"J72Backup" else sample,
                          following, 4, 2000, 16)
            mem = bytearray(4*page)
            tail = 15
            start = page - len(record) + tail
            mem[start:page] = record[:-tail]
            # A plausible but unrelated tail in the adjacent physical page.
            mem[page:page+tail] = b"X"*(tail-1) + b"\0"
            def read():
                return [row[-1] for row in decoder["text_entries"](bytes(mem), tag)]
            adjacent = read()
            self.assertNotEqual(adjacent, [sample])
            split = record[-tail:] + after
            mem[2*page:2*page+len(split)] = split
            self.assertEqual(read(), [sample])
            # A distinct valid payload must remain different from the backup.
            mem[2*page+tail-2] = ord("1")
            self.assertEqual(read(), [sample[:-1] + b"1"])
            # No unique successor. Preserve the original conflict.
            mem[3*page:3*page+len(split)] = split
            self.assertEqual(read(), adjacent)

    def test_split_display_needs_independent_event_and_unique_neighbors(self):
        read, h = decoder["split_launch_display"], decoder["HEADER"]
        page = 16384
        mem = bytearray(page*6)
        name = b"com.android.documentsui/.files.FilesActivity"
        msg = b"Displayed "+name+b" for user 0: +625ms"
        event = decoder["WINDOW_TAG"]+bytes(4)+b"\x02"+len(name).to_bytes(4,"little")+name+b"\0"+(625).to_bytes(4,"little")
        def row(n, data):
            return h.pack(1000,225,228,n,450,n*1000,len(data))+data
        before = row(98,b"\x04Manager\0before\0")
        after = row(101,b"\x04Manager\0after\0")
        display = row(100,b"\x04ActivityTaskManager\0"+msg+b"\0")
        mem[32:32+len(row(99,event))] = row(99,event)
        mem[page-len(before)-11:page] = before+display[:11]
        body = display[11:]+after
        mem[3*page:3*page+len(body)] = body
        self.assertEqual(list(read(mem,225)), [(1000,225,100,4,msg,450000100000)])
        self.assertFalse(list(read(mem,226)))
        for offset in (32+8,32+h.size+21,32+h.size+len(event)-4,page-11-len(before)+12,
                       page-11,3*page+1,3*page+len(display)-11+12):
            bad = mem.copy()
            bad[offset] ^= 1
            self.assertFalse(list(read(bad,225)),offset)
        mem[5*page-11:5*page] = display[:11]
        self.assertFalse(list(read(mem,225)))

    def test_clock_launch_spans_are_server_scoped(self):
        tag = b"ActivityTaskManager"
        start = b"START u0 {act=android.intent.action.MAIN cat=[android.intent.category.LAUNCHER] cmp=com.android.deskclock/.DeskClock} result code=0"
        launched = b"Start proc 505:com.android.deskclock/u0a51 for next-top-activity {com.android.deskclock/com.android.deskclock.DeskClock}"
        visible = b"Displayed com.android.deskclock/.DeskClock for user 0: +602ms"
        def row(seq, msg, ns, label=tag, uid=1000):
            data = b"\x04"+label+b"\0"+msg+b"\0"
            return decoder["HEADER"].pack(uid, 225, 228, seq, 450, ns, len(data))+data
        read = decoder["launch_spans"]
        launch = row(100, start, 2000000)
        draw = row(203, visible, 602200000)
        report = read(draw + launch + launch + row(109, launched, 7800000, b"ActivityManager"), 225)
        self.assertEqual(report, {"Clock": dict(start_seq=100, display_seq=203,
                                              start_to_display_ms=600.2, start_to_proc_ms=5.8)})
        self.assertEqual(list(decoder["app_display_times"](draw)), [(203, "Clock", 602)])
        self.assertNotIn("start_to_proc_ms", read(launch+draw, 225)["Clock"])
        self.assertEqual(read(launch+draw, 227), {})
        for bad in (launch + draw[:-1], launch + row(99, visible, 602200000),
                    row(100, start, 700000000) + draw, row(100, start, 1, uid=0) + draw,
                    launch+row(101, start, 3000000)+draw, launch+row(203, visible, 1_000_000_000),
                    b"\0"*(16384-4)+launch+draw, row(100,start[:-1]+b"1",2000000)+draw):
            self.assertEqual(read(bad, 225), {})
        with self.assertRaisesRegex(ValueError, "Conflicting launch"):
            read(launch+row(100, start, 3000000)+draw, 225)

    def test_files_first_and_reopen_logs_are_separate(self):
        def row(i, message):
            label = b"ActivityTaskManager"
            buf = b"\x04"+label+b"\0"+message+b"\0"
            return decoder["HEADER"].pack(1000, 825, 828, i, 450, i*1000000, len(buf))+buf
        launcher = b"START u0 {cat=[android.intent.category.LAUNCHER] cmp="
        open_files = launcher+b"com.android.documentsui/.LauncherActivity} result code=0"
        files = b"START u0 {cmp=com.android.documentsui/.files.FilesActivity} result code="
        screen = b"Displayed com.android.documentsui/.files.FilesActivity for user 0: +3ms"
        clock = launcher+b"com.android.deskclock/.DeskClock} result code="
        clock_screen = b"Displayed com.android.deskclock/.DeskClock for user 0: +2ms"
        events = [open_files, files+b"0", screen, clock+b"0", clock_screen,
                  open_files, files+b"2", screen, clock+b"2"]
        def encode(seq):
            return b"".join(row(i, event) for i, event in enumerate(seq, 1))
        read = decoder["launch_spans"]
        data = encode(events)
        self.assertNotIn("Files", read(data, 825))
        spans = read(data, 825, reopen=True)
        self.assertEqual(spans["Files"]["start_seq"], 1)
        self.assertEqual(spans["Reopen Files"]["display_seq"], 8)
        self.assertEqual(spans["Reopen Files"]["start_to_redirect_ms"], 1)
        with self.assertRaisesRegex(ValueError, "Files start 1/2"):
            read(encode(events[:5]+events[6:]), 825, reopen=True)
        for bad in [events[:-1], events+[open_files], events[:6]+events[7:],
                    events[:6]+[screen, files+b"2", clock+b"2"]]:
            with self.assertRaises(ValueError):
                read(encode(bad), 825, reopen=True)

    def test_files_redirect_is_not_a_second_launcher_start(self):
        tag = b"ActivityTaskManager"
        launch = entry(b"START u0 {cat=[android.intent.category.LAUNCHER] cmp=com.android.documentsui/.LauncherActivity} result code=0", tag, 4, seq=100)
        redirect = entry(b"START u0 {cmp=com.android.documentsui/.files.FilesActivity (has extras)} result code=0", tag, 4, seq=200)
        layout = entry(b"Displayed com.android.documentsui/.files.FilesActivity for user 0: +600ms", tag, 4, seq=300)

        def stamp(buf, delta_ms):
            h = decoder["HEADER"]
            values = list(h.unpack_from(buf))
            values[5] += delta_ms*1000000
            return h.pack(*values) + buf[h.size:]

        read = decoder["launch_spans"]
        self.assertEqual(read(launch+stamp(redirect, 60)+stamp(layout, 650), 225),
                         {"Files": dict(start_seq=100, display_seq=300,
                                        start_to_display_ms=650, start_to_redirect_ms=60)})
        self.assertEqual(read(redirect+stamp(layout, 650), 225), {})

    def test_activity_display_times(self):
        read = decoder["app_display_times"]
        tag = b"ActivityTaskManager"
        start = b"Displayed com.android.settings/.Settings for user 0: +"
        files = b"Displayed com.android.documentsui/.files.FilesActivity for user 0: +"
        good = entry(start + b"2s325ms", tag, 4, seq=10)
        later = entry(files + b"760ms", tag, 4, seq=20)
        self.assertEqual(list(read(later + good + good)), [(10, "Settings", 2325), (20, "Files", 760)])
        self.assertEqual(list(read(good + entry(start + b"2s", tag, 4, seq=10))), [])
        for bad in (good[:-1], entry(start + b"1s", tag, 4, uid=2000), entry(start, tag, 4),
                    entry(start + b"1234ms", tag, 4), entry(start + b"1s private", tag, 4),
                    entry(start.replace(b".Settings", b".FallbackHome") + b"1s", tag, 4)):
            self.assertEqual(list(read(bad)), [])

    def test_damaged_single_page_timing_copy(self):
        tag = b"SystemServerTiming"
        body = b"OnBootPhase_500_com.android.server.locales.LocaleManagerService"
        corrupt = entry(b"On\xff\x00\x00" + body[5:], tag, 2, uid=0xffff0000)
        valid = entry(body, tag, 2)
        conflict = entry(body+b" changed", tag, 2)
        rows = list(decoder["text_entries"](corrupt + valid + conflict, tag))
        self.assertEqual([r[-1] for r in rows], [body, body+b" changed"])

    def test_retained_display_phase(self):
        detect = decoder["last_display_event"]
        tag = b"SystemServerTiming"
        start = b"OnBootPhase_100_com.android.server.display.DisplayManagerService"
        end = start + b" took to complete: 352ms"
        self.assertEqual(detect(entry(end, tag) + entry(start, tag, seq=1)), "finished")
        self.assertEqual(detect(entry(start, tag) + entry(end, tag, seq=5)), "entered")
        for data in (entry(start, tag, uid=2000), entry(end, tag)[:-1], entry(start),
                     entry(end + b" private", tag), start):
            self.assertIsNone(detect(data))

    def check(self, data, expected):
        out = io.StringIO()
        with redirect_stdout(out):
            self.assertEqual(decoder["check_exit"](data), expected)
        text = out.getvalue()
        self.assertEqual(evaluate(self.run_log + text)[1], expected)
        self.assertNotIn("private", text)
        return text

    def test_exit_scan_needed_before_success(self):
        self.assertEqual(evaluate(self.run_log)[1], 2)
        self.check(self.uptime, 0)
        self.check(bytes(1024), 2)
        self.check(self.uptime[:-1], 2)
        self.check(entry(b"Boot completed", tag=b"ActivityManager", uid=10999), 2)

    def test_vulkan_sync_failure_requires_matching_fatal(self):
        msg = (b"init: Vulkan device does not support sufficient external semaphore sync fd features. "
               b"exportFromImportedHandleTypes 0x0 (needed 0x10) compatibleHandleTypes 0x0 (needed 0x10) "
               b"externalSemaphoreFeatures 0x0 (needed 0x3) , bailing")
        error = entry(msg, b"RenderEngine", seq=737)
        fatal = entry(decoder["RE_ABORT"], b"RenderEngine", 7, seq=738)
        self.check(self.uptime + error, 0)
        self.check(self.uptime + fatal[:-1], 0)
        self.check(self.uptime + entry(decoder["RE_ABORT"], b"RenderEngine", 7, 10044), 0)
        self.assertIn("missing SYNC_FD", self.check(self.uptime + fatal + error, 1))
        self.assertIn("SYNC_FD", list(decoder["records"](error))[0][-1])
        for unrelated in (entry(msg, b"RenderEngine", seq=739), entry(msg, b"RenderEngine", uid=10044),
                          entry(msg + b" private", b"RenderEngine"), entry(msg, b"Other"),
                          error[:4] + (226).to_bytes(4, "little") + error[8:]):
            self.assertNotIn("SYNC_FD", self.check(self.uptime + fatal + unrelated, 1))

    def test_adbe_requires_visible_frame(self):
        log = header + "VM only: J72t ADBE userspace, simulated XR24+AR24 plane at 1536x2048\n" + events + home
        self.assertEqual(evaluate(log)[1], 2)
        self.assertEqual(evaluate(log + "29.95s observed AR24 launcher frame\n")[1], 0)
        self.assertEqual(evaluate(log + "30.01s observed AR24 launcher frame\n")[1], 1)
        message = b"Client layer must be always usable by DRM/KMS"
        self.check(self.uptime + entry(message, tag=b"drmhwc", uid=1003) * 3, 0)
        self.check(self.uptime + b"".join(entry(message, tag=b"drmhwc", uid=1003, seq=i)
                                         for i in (99, 100, 101)), 1)
        self.check(self.uptime + entry(message, tag=b"drmhwc", uid=11000), 0)
        self.check(self.uptime + entry(b"could not create drm fb -22", tag=b"drmhwc"), 0)

    def test_drm_retained_failures(self):
        def record(msg, seq, **kwargs):
            return entry(msg, tag=b"drmhwc", seq=seq, **kwargs)
        for msg in (b"Failed to import prime fd 61 ret=-22", b"failed to import prime fd 32 errno=22",
                    b"could not create drm fb -22", b"Failed to commit pset ret=-22\n",
                    b"Composite failed for pipeline private"):
            two = self.uptime + record(msg, 10) + record(msg, 11, uid=1003)
            self.check(two + record(msg, 10) * 5, 0)
            self.check(two + record(msg, 12), 1)
            for invalid in (record(msg, 12, uid=11111), record(msg, 12, priority=4),
                            record(msg, 12)[:-1], record(msg + b"\0private", 12), msg):
                self.check(two + invalid, 0)
        mixed = self.uptime + record(b"Failed to import prime fd 45 ret=-22", 8)
        mixed += record(b"failed to import prime fd 81 errno=22", 9)
        mixed += record(b"Failed to import prime fd 9 ret=-22", 10)
        self.assertIn("DRM PRIME import errors (3)", self.check(mixed, 1))
        self.check(self.uptime + record(b"Failed to clean-up active composition for pipeline private", 55), 1)
        self.assertIn("Files crash", self.check(entry(self.crash.replace(b"settings", b"documentsui")), 1))

    def test_camera_button_interval(self):
        read = decoder["camera_gesture_intervals"]
        msg = b"Power button double tap gesture detected, launching camera. Interval=269ms"
        tag = b"GestureLauncherService"
        valid = entry(msg, tag, 4)
        self.assertEqual(read(valid * 2), [269])
        for bad in (valid[:-1], entry(msg, tag, 4, 2000), entry(msg, tag, 6), entry(msg + b" stack", tag, 4),
                    entry(msg.replace(b"269", b"300"), tag, 4), entry(msg, b"Other", 4)):
            self.assertFalse(read(bad))

    def test_runtime_and_native(self):
        native = entry(b"Fatal signal 6 (SIGABRT) in tid 228 (bt), pid 225 (droid.bluetooth)",
                       tag=b"libc", priority=7)
        data = self.uptime + native + entry(self.crash) * 2
        text = self.check(data, 1)
        self.assertIn("VM runtime failure: Bluetooth fatal signal", text)
        self.assertEqual(text.count("VM runtime failure: Settings crash"), 1)
        self.assertIn("SystemUI crash", self.check(entry(self.crash.replace(b"settings", b"systemui")), 1))
        self.assertIn("Launcher3 crash", self.check(entry(self.crash.replace(b"settings", b"launcher3")), 1))
        self.assertIn("Camera2 crash", self.check(entry(self.crash.replace(b"settings", b"camera2")), 1))
        self.assertIn("Android process crash", self.check(entry(self.crash.replace(b"settings", b"private")), 1))
        self.assertIn("system_server crash", self.check(entry(b"*** FATAL EXCEPTION IN SYSTEM PROCESS: main"), 1))

    def test_reject_incomplete_or_unrelated_reports(self):
        msg = self.crash
        self.check(entry(msg)[1:], 2)
        for invalid in (msg, entry(msg)[:-1], entry(msg, priority=4),
                        entry(msg, tag=b"ActivityManager"), entry(msg.replace(b"225", b"226")),
                        entry(b"literal " + msg), entry(msg.replace(b"225\n", b"2255x\n")),
                        entry(msg.replace(b"225\n", b"225\0\n")), entry(msg.split(b"\n")[0]),
                        entry(b"*** FATAL EXCEPTION IN SYSTEM PROCESS: main", uid=10999)):
            self.check(self.uptime + invalid, 0)


class BootReport(unittest.TestCase):
    def test_profiles_and_late_crashes(self):
        quick = header.replace(module["PROFILE"], module["INTERACTIVE"])
        self.assertEqual(evaluate(quick + events + home)[1], 2)
        run = quick + events.replace("portrait modeset", "interactive modeset") + home
        self.assertEqual(evaluate(run)[1], 0)
        self.assertIn("768x1024", evaluate(run)[0])
        self.assertEqual(evaluate(run + "VM runtime failure: SystemUI crash\n")[1], 1)
        self.assertEqual(evaluate(run + "VM runtime failure: Settings crash\n")[1], 1)

    def test_deadline(self):
        self.assertEqual(evaluate(header + events + home)[1], 0)
        self.assertEqual(evaluate(header + events + home.replace("29.9", "30.0"))[1], 1)

    def test_launcher_process_is_insufficient(self):
        self.assertEqual(evaluate(header + events + "19.0s observed Launcher3 process via logd")[1], 2)

    def test_no_combining_runs(self):
        with self.assertRaises(ValueError):
            evaluate(header + events + header + home)
        with self.assertRaises(ValueError):
            evaluate(header + events + "0.1s observed Launcher3 activity displayed")

    def test_completed_preview_requires_native_audit(self):
        run = header + "VM primary plane preview enabled\n" + events + home
        self.assertEqual(evaluate(run)[1], 2)
        complete = run + "VM native signal scan finished\n"
        self.assertEqual(evaluate(complete)[1], 0)
        for event in ("system_server fatal signal", "Bluetooth fatal signal", "native process fatal signal"):
            self.assertEqual(evaluate(complete + f"31.2s observed {event} via logd")[1], 1)
        self.assertIn("29.999s", evaluate(complete.replace("29.9", "29.999"))[0])

    def test_touch_confirmation_required_when_enabled(self):
        log = header + "VM H4 app drawer and Home required\n" + events + home
        self.assertEqual(evaluate(log)[1], 2)
        self.assertEqual(evaluate(log + "VM H4 app drawer and Home verified\n")[1], 0)

    def test_fault(self):
        self.assertEqual(evaluate(header + events + home + "30.0s observed Zygote termination")[1], 1)


if __name__ == "__main__":
    unittest.main()
