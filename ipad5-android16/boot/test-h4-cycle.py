"""Image-free Android power-button and post-wake gesture checks."""
import json
from pathlib import Path
import runpy
import unittest
from unittest.mock import Mock, patch

here = Path(__file__).parent
probe = runpy.run_path(str(here / "check-h4-cycle.py"))
report = runpy.run_path(str(here / "report-j72t-vm.py"))["display_cycle"]
BASE = b"\xff\xff?J72VM DWI slot=3 sec=134 uid=1000 pid=658 level=789 end\0"
OFF = b"\xff\xff?J72VM DWI blank ms=153050 uid=1000 pid=658 level=0 end\0"
ON = b"\xff\xff?J72VM DWI restore ms=156050 uid=1000 pid=658 level=789 end\0"
SLEEP = b"Going to sleep due to power_button (uid 1000, screenOffTimeout=120000)"
WAKE = b"Waking up from Asleep (uid=1000, reason=WAKE_REASON_POWER_BUTTON, details=android.policy:POWER)..."
PREFIX = """VM synthetic power required
VM virtual backlight required
VM display cycle required
VM display blank observed
VM display brightness restored
VM battery icons verified offline charging unplugged
VM synthetic power verified offline USB AC unplugged
VM virtual backlight writer verified 789 402 1578 789
VM display cycle verified """
TIMES = dict(blank_ms=400.1, off_interval_ms=3000, active_ms=550, suspend_ms=2450, restore_ms=327.8,
             home_ms=721.9, wakeDrawer_ms=967.8, wakeReturn_ms=1411.2)


CLOCKS = b"\xff\xff?J72VM DWI clocks elapsed=3000 active=550 end"


ENTER = b"\xff\xff?PM: suspend entry (s2idle)\0"
EXIT = b"\xff\xff?PM: suspend exit\0"


class Taskbar(unittest.TestCase):
    audit = runpy.run_path(str(here / "audit-h4-taskbar.py"))

    def test_tablet_wake_masks_reject_fades_and_displaced_pixels(self):
        settled = runpy.run_path(str(here / "h4-input-check.py"))["settled_buttons"]
        rgb = bytearray(384 * 512 * 3)
        # Thresholded Back, Home and Recents from the tablet308 dock.
        shapes = [
            [(10, 1), (8, 4), (7, 5), (5, 7), (4, 8), (5, 7), (7, 5), (9, 3)],
            [(6, 2), (4, 6), (3, 7), (3, 8), (3, 8), (3, 8), (3, 7), (4, 5)],
            [(0, 0)] + [(3, 8)] * 6 + [(3, 7)],
        ]
        for x, rows in zip((260, 295, 329), shapes):
            for y, (left, width) in enumerate(rows, 455):
                k = 3 * (384 * y + x + left)
                rgb[k:k+3*width] = b"\xff" * (3*width)
        self.assertTrue(settled(rgb))
        self.assertFalse(settled(rgb[:-3]))
        for x in (268, 299, 332):
            k = 3 * (384 * 456 + x)
            faded = rgb.copy()
            faded[k] = 224
            self.assertFalse(settled(faded))
            faded[k-3:k] = b"\xff" * 3
            self.assertEqual(self.audit["buttons"](faded), self.audit["buttons"](rgb))
            self.assertFalse(settled(faded))

    def test_glyph_regions_are_independent(self):
        rgb = bytearray(384 * 512 * 3)
        for i, x in enumerate((260, 295, 329)):
            pos = 3 * (384 * 452 + x)
            rgb[pos:pos + (i+1)*3] = b"\xff\xff\xff" * (i+1)
        self.assertEqual(self.audit["buttons"](rgb), [1, 2, 3])
        with self.assertRaises(ValueError):
            self.audit["buttons"](rgb[:-1])

    def test_require_every_button_and_a_fresh_launcher_frame(self):
        summarize = self.audit["summarize"]
        ref = dict(seq=1, time_us=153000100, buttons=[40, 51, 55], launcher=True)
        same_ms = dict(ref, seq=2, time_us=156000925)
        partial = dict(ref, seq=4, time_us=156010000, buttons=[40, 0, 55])
        wrong = dict(ref, seq=5, time_us=156020000, launcher=False)
        ok = dict(ref, seq=6, time_us=156030000)
        out = summarize([ref, same_ms, partial, wrong, ok], 153000, 156000)
        self.assertEqual(out["first_verified_home_us"], 30000)
        self.assertEqual(out["absent_samples"], dict(back=0, home=1, recents=0))
        self.assertEqual(out["skipped_updates"], 1)
        for frames in ([], [ref], [ref, same_ms], [ref, partial], [ref, wrong],
                       [ref, wrong, partial, ok], [same_ms, ok], [ref, ref, ok]):
            with self.assertRaises(ValueError):
                summarize(frames, 153000, 156000)

    def test_immediate_taskbar_requires_press_composer_and_display_cycle(self):
        options = runpy.run_path(str(here / "report-h4-apps.py"))["vm_options"]
        lines = ["VM HEVC release probe staged", "VM H4 format service verified",
                 "VM H4 composer replacement verified", "VM H4 YV12 allocator verified",
                 "VM H4 FP16 client allocator verified", "VM H4 RGB10_A2 windows required",
                 "VM taskbar show delay removed", "VM software press feedback verified",
                 "VM HEVC pixels and looper exit verified", "VM H4 window pixels and queues verified"]
        text = "\n".join(lines) + "\n" + PREFIX.replace(
            "VM display blank", "VM wake frame after restore required\nVM display blank").replace(
            "VM battery icons", "VM wake frame after restore us 108443\nVM battery icons") + json.dumps(TIMES)
        self.assertTrue(options(text)["immediate_taskbar"])
        events = ["VM BootReceiver bounded lookup staged", "VM BootReceiver observer staged",
                  "VM BootReceiver event activation verified", "VM BootReceiver bounded lookup verified"]
        with_log = "VM init kernel logging requested\nVM expanded init log verified\n" + text + "\n"
        self.assertEqual(options(with_log + "\n".join(events))["bootreceiver_event"], "lookup")
        self.assertEqual(options(with_log + "\n".join(events[1:3]))["bootreceiver_event"], "control")
        denial = "VM control observed original tracefs directory denial"
        control = [events[1], denial, events[2]]
        self.assertTrue(options(with_log + "\n".join(control))["bootreceiver_control_denial"])
        for bad in (events[1:], events[:-1], events + events, events[::-1], events[:1] + events[2:],
                    control + [denial], [denial] + events[1:3], events + [denial]):
            with self.assertRaises(ValueError):
                options(with_log + "\n".join(bad))
        with self.assertRaises(ValueError):
            options(text + "\n" + "\n".join(events))
        for bad in (text.replace(lines[2], ""), text.replace(lines[7], ""),
                    text.replace(lines[6], lines[6] + "\n" + lines[6]), "\n".join(lines)):
            with self.assertRaises(ValueError):
                options(bad)

    def test_dock_and_stock_inventory_pins_are_disjoint(self):
        press = runpy.run_path(str(here / "h4-press.py"))
        self.assertEqual(set(press["IMMEDIATE"]), {".apk", ".odex", ".vdex"})
        for kind, (old, new) in press["IMMEDIATE"].items():
            self.assertEqual(press["PINS"][kind][0], old)
            self.assertNotEqual(press["PINS"][kind][1], new)
        with self.assertRaises(ValueError):
            press["immediate_taskbar"](bytes(32))


class BootReceiver(unittest.TestCase):
    event = runpy.run_path(str(here / "h4-boot-event.py"))

    def test_only_wait_for_the_existing_enable_file(self):
        write = self.event["WRITE"]
        prepare = self.event["prepare"]
        original = b"on boot\n" + write
        fixed = prepare(original)
        self.assertEqual(fixed, b"on boot\n" + self.event["WAIT"] + write)
        for bad in (b"", fixed, original + original, original.replace(b" 1\n", b" 0\n")):
            with self.assertRaises(ValueError):
                prepare(bad)

    def test_event_requires_kernel_activation_and_exact_lookup(self):
        active = b"\xff\xff?J72VM error_report_end active five samples end"
        off = b"\xff\xff?J72VM error_report_end initially inactive end"
        lookup = self.event["LOOKUP"]
        ok = lookup + b"took 0ms"
        denial = b'avc: denied { write } for name="error_report_end" dev="tracefs"'
        failed = b"init: Command 'write " + self.event["ENABLE"] + b" 1' failed"

        def run(parts, wait=True):
            seen = set()
            for entry in parts:
                self.event["observe"](entry, seen)
            with patch("builtins.print"):
                self.event["verify"](seen, wait)

        run([off, ok, ok, active])
        run([off, active], False)
        run([off, denial, active], False)
        with self.assertRaises(ValueError):
            run([off, ok, active], False)
        for data in ([ok, active], [off, ok], [off, active], [off, ok, active, denial],
                     [off, ok, active, failed], [off, ok, active, lookup + b"timed out"],
                     [off, lookup + b"took ", active], [off, ok, active[3:]],
                     [off, ok, active, b"\xff\xff?J72VM error_report_end timeout end"]):
            with self.subTest(data=data), self.assertRaises(ValueError):
                run(data)


class AudioStartup(unittest.TestCase):
    def test_startup_boundaries_and_display_warning(self):
        check = probe["check_startup_power"]
        rows = [(1000, 834, 5738, 3, b"StartAudioService"),
                (1000, 834, 5780, 2, b"StartAudioService took to complete: 55ms"),
                (1000, 834, 5856, 3, b"OnBootPhase_500_com.android.server.power.PowerManagerService")]
        bad = (1000, 834, 5778, 7, b"Tried to acquire wake lock for invalid display: 0\n")
        check([(1000, 856, *bad[2:])], rows + rows, 834)
        with self.assertRaisesRegex(ValueError, "Invalid display"):
            check([bad], rows, 834)
        for incomplete in (rows[1:], rows[:2], rows[::2], [*rows[:2], (1000, 834, 5779, *rows[2][3:])],
                           [*rows, (1000, 834, 5781, *rows[1][3:])]):
            with self.assertRaisesRegex(ValueError, "Incomplete"):
                check([], incomplete, 834)

    def test_wake_report_requires_both_markers_and_pcm(self):
        check = runpy.run_path(str(here / "report-j72t-vm.py"))["startup_wake"]
        start = "VM AudioService partial wake lock and ARM64 services verified\n"
        end = "VM AudioService startup wake check passed\n"
        self.assertIsNone(check(""))
        with self.assertRaises(ValueError):
            check(start + end)
        with patch.dict(check.__globals__, silent_pcm=lambda log: True):
            self.assertIn("CPU-only", check(start + end))
            for text in (start, end, start + end + end, end + start):
                with self.assertRaises(ValueError):
                    check(text)


class DisplayCycle(unittest.TestCase):
    def test_power_messages_across_noncontiguous_guest_pages(self):
        decoder = runpy.run_path(str(here / "read-vm-logd.py"))
        header = decoder["HEADER"]
        read = decoder["power_entries"]
        page = 16384
        sleep = SLEEP[:-1] + b", activityTimeoutWM=-1, maxDimRatio=0.2, maxDimDur=7000)..."

        def split(msg, at, pid=811, delta=1, sec=40, twice=False):
            mem = bytearray(5*page)
            raw = b"\x04PowerManagerService\0" + msg + b"\0"
            offset = page - at - header.size
            mem[offset:page] = header.pack(1000, 811, 813, 2000, 40, 1, len(raw)) + raw[:at]
            other = b"\x04DisplayPowerController\0event\0"
            tail = raw[at:] + header.pack(1000, pid, 814, 2000 + delta, sec, 2, len(other)) + other
            mem[3*page:3*page+len(tail)] = tail
            if twice:
                mem[2*page:2*page+len(tail)] = tail
            return mem

        for msg in (WAKE, sleep, WAKE.replace(b"POWER_BUTTON", b"APPLICATION")):
            for cut in (*range(1, len(decoder["POWER_PREFIX"])+1), 25, 61, len(msg) + 17):
                mem = split(msg, cut)
                self.assertEqual(list(read(mem, 811)), [(1000, 811, 2000, 4, msg)])
                self.assertFalse(list(read(mem, 812)))
        for kw in (dict(pid=812), dict(delta=0), dict(delta=65), dict(sec=41), dict(twice=True)):
            for cut in (1, 13, 51):
                self.assertFalse(list(read(split(WAKE, cut, **kw), 811)))
        damaged = split(WAKE, 8)
        damaged[3*page] ^= 1
        self.assertFalse(list(read(damaged, 811)))
        contiguous = split(WAKE, 10)
        contiguous[page:2*page] = contiguous[3*page:4*page]
        self.assertFalse(list(read(contiguous, 811)))
        contiguous[3*page:4*page] = bytes(page)
        self.assertEqual(list(read(contiguous, 811)), [(1000, 811, 2000, 4, WAKE)])
        self.assertFalse(list(read(split(WAKE[:-3], 65), 811)))

    def test_shell_power_sampler_filters_pid_uid_reason_and_duplicates(self):
        import subprocess
        source = (here / "sample-h4-sleep.sh").read_text()
        source = source.replace("read -r now rest < /proc/uptime", "now=162.01")
        mock = """
pidof() {
    case "$*" in
        "-s system_server") echo 811 ;;
        surfaceflinger) echo 712 ;;
        *) return 1 ;;
    esac
}
getprop() { test "$*" = init.svc.surfaceflinger && echo running; }
logcat() {
    test "$*" = "-b system -d -v brief --pid=811 --uid=1000 -s PowerManagerService:I" || exit 1
    cat
}
log() { printf '%s\\n' "$*"; }
"""
        prefix = "I/PowerManagerService(  811): "
        off, on = prefix + SLEEP.decode() + "\n", prefix + WAKE.decode() + "\n"
        for row, expected in ((off + on, "SW"), (off, "S"), (on, "W"), ("", "none"),
                              (on + off, "WS"), (off + on * 2, "conflict"),
                              (off.replace("811", "911") + on, "conflict"),
                              (off + on.replace("POWER_BUTTON", "CAMERA"), "conflict"),
                              (off.replace("power_button", "timeout") + on, "conflict")):
            p = subprocess.run(["bash", "-c", mock + source], input=row, text=True,
                               capture_output=True, check=True)
            self.assertEqual(p.stdout, f"-p i -t J72VMPmAudit 811 162.01 {expected} 712 running\n")

        for bad, reason in (("echo 712", "surfaceflinger"), ("echo running", "getprop")):
            run = subprocess.run(["bash", "-c", mock.replace(bad, "echo 712 713") + source],
                                 input=off + on, text=True, capture_output=True)
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("error " + reason, run.stdout)

    def test_compositor_matches_startup_identity(self):
        check = probe["sleep_audit"]
        def verify(tail):
            return check([(2000, 761, 20312, 4, b"811 162.02 SW " + tail)], 811, 3000, sf_pid=712)
        self.assertEqual(verify(b"712 running"), 20312)
        for bad in (b"713 running", b"712 stopped", b"712 running extra", b""):
            with self.assertRaises(ValueError):
                verify(bad)

    def test_audit_rejects_old_or_wrong_server_and_conflicting_result(self):
        check = probe["sleep_audit"]
        body = b"811 162.02 SW 712 running"
        row = (2000, 761, 20312, 4, body)
        self.assertEqual(check([row, row], 811, 3000), 20312)
        malformed = (b"811 162.02 WS", b"812 162.02 SW", b"811 161.99 SW",
                     b"811 162.02 conflict", b"811 162.02 W")
        for bad in ([], [(1000, *row[1:])], [(2000, 761, 3000, 4, body)], [row, (2000, 762, 20313, 4, body)],
                    *([(*row[:4], value + b" 712 running")] for value in malformed)):
            with self.assertRaises(ValueError):
                check(bad, 811, 3000)

    def test_wait_for_live_sleep_result_retries_only_absence_before_exit(self):
        wait = probe["wait_for_audit"]
        row = (2000, 765, 20312, 4, b"811 164.21 SW 712 running")
        read = Mock(side_effect=[[], [row]])
        with patch("time.sleep"):
            self.assertEqual(wait(read, 811, 3000), 20312)
        self.assertEqual(read.call_count, 2)
        with patch("time.monotonic", side_effect=[0, 1, 16]), patch("time.sleep"):
            with self.assertRaisesRegex(ValueError, "timed out"):
                wait(lambda: [], 811, 3000)
        for problem in ("pidof", "logcat", "classify", "surfaceflinger", "getprop"):
            read = Mock(side_effect=[[(*row[:4], b"error " + problem.encode())], [row]])
            with self.assertRaisesRegex(ValueError, problem):
                wait(read, 811, 3000)
            self.assertEqual(read.call_count, 1)

    def test_replay_of_power_snapshots_includes_conflicts_and_checks_sequence(self):
        early = "VM early power events [(127, 'off'), (203, 'on')]"
        late = "VM late power events [(203, 'on')]"
        setup = PREFIX.replace("VM display blank observed",
                               "VM wake frame after restore required\nVM display blank observed")
        restore = "VM wake frame after restore us 127000"
        ok = setup.replace("VM battery icons", f"{restore}\n{early}\n{late}\nVM battery icons") + json.dumps(TIMES)
        self.assertEqual(report(ok)["power_event_counts"], dict(early=2, late=1))
        buttons = "VM wake buttons verified after partial frames 2"
        required_buttons = "VM wake buttons required"
        settled = ok.replace("VM wake frame after restore required",
                             required_buttons + "\nVM wake frame after restore required").replace(
                                 restore, buttons + "\n" + restore)
        self.assertEqual(report(settled)["partial_button_frames"], 2)
        for bad in (settled.replace(required_buttons, ""), settled.replace(buttons, ""),
                    settled + "\n" + buttons, settled.replace(buttons, buttons[:-1] + "-1"),
                    settled.replace(buttons + "\n" + restore, restore + "\n" + buttons)):
            with self.assertRaises(ValueError):
                report(bad)
        required = "VM Android sleep audit required\n"
        verified = "VM Android sleep audit verified 501"
        live = "VM live sleep audit observed 501"
        checked = required + ok.replace(late, live + "\n" + late + "\n" + verified)
        self.assertEqual(report(checked)["power_event_counts"]["system_log"], 2)
        blank = "VM blank power events [(127, 'off')]"
        sf = "VM Android compositor audit "
        staged = (checked.replace(early, "VM early power events []")
                  .replace("VM display blank observed", "VM display blank observed\n" + blank)
                  .replace(required, required + sf + "required\n")
                  .replace(live, live + "\n" + sf + "running 501")
                  .replace(verified, verified + "\n" + sf + "verified 501"))
        self.assertEqual(report(staged)["power_event_counts"], dict(
            blank=1, early=0, late=1, system_log=2, compositor_running=True))
        for bad in (staged.replace(blank, ""), staged.replace(blank, blank + "\n" + blank),
                    staged.replace(blank, blank.replace("off", "on")),
                    staged.replace(sf + "running 501", sf + "running 502"),
                    staged.replace(sf + "verified 501", "")):
            with self.assertRaises(ValueError):
                report(bad)
        for bad in (checked.replace(required, ""), checked.replace(verified, ""),
                    checked.replace(live, ""), checked.replace(live, live.replace("501", "504")),
                    checked.replace("501", "202"), checked.replace("501", "203"),
                    checked + "\n" + verified, required + verified + "\n" + ok):
            with self.assertRaises(ValueError):
                report(bad)
        for bad in (ok.replace(early, ""), ok.replace(late, ""), ok.replace("203", "127"),
                    ok.replace(early, late), ok.replace(late, late.replace("203", "204")),
                    ok.replace(late, late.replace("on", "other")), ok.replace("127,", "999,"),
                    ok.replace(restore, ""), ok.replace(early + "\n" + late, late + "\n" + early),
                    ok.replace(late, "") + "\n" + late):
            with self.assertRaises(ValueError):
                report(bad)

    def test_power_management_messages_bracketed_by_screen_transitions(self):
        check = probe["suspend_evidence"]
        check(OFF + ENTER + EXIT + ON)
        check(EXIT + ON + BASE + OFF + ENTER)
        for bad in (OFF + ON, ENTER + OFF + EXIT + ON, OFF + EXIT + ENTER + ON,
                    OFF + ENTER * 2 + EXIT + ON, OFF + ENTER + ON + EXIT):
            with self.assertRaises(ValueError):
                check(bad)

    def test_suspend_excluded_from_gesture_interval(self):
        measure = probe["clocks"]
        self.assertEqual(measure(CLOCKS, 3001), 550)
        for data in (b"", CLOCKS * 2, CLOCKS.replace(b"550", b"100"),
                     CLOCKS.replace(b"550", b"3050"), CLOCKS.replace(b"3000", b"3050")):
            with self.assertRaises(ValueError):
                measure(data, 3000)

    def test_kernel_writes(self):
        state = probe["state"]
        self.assertEqual(state(BASE), [])
        self.assertEqual(state(BASE + OFF), [153050])
        self.assertEqual(state(BASE + OFF + ON), [153050, 156050])
        for bad in (OFF, BASE + ON, BASE + BASE, BASE + OFF * 2, BASE + OFF + ON * 2,
                    BASE + OFF.replace(b"=0 end", b"=1 end"),
                    BASE + OFF + ON.replace(b"789", b"780"),
                    BASE + OFF + ON.replace(b"658", b"659"),
                    BASE + OFF.replace(b"uid=1000", b"uid=2000"),
                    BASE + OFF + ON.replace(b"156050", b"153200")):
            with self.assertRaises(ValueError):
                state(bad)

    def test_power_manager(self):
        check = probe["framework"]
        off = (1000, 811, 123, 4, SLEEP)
        on = (1000, 811, 150, 4, WAKE)
        check([on, off, on], 811, 120)
        self.assertEqual(probe["transitions"]([on, off, on], 811, 120), [(123, "off"), (150, "on")])
        # A contradictory wake observed in only one snapshot must still fail.
        conflict = (1000, 811, 150, 4, WAKE.replace(b"POWER_BUTTON", b"CAMERA_LAUNCH"))
        for early, late in (([off, conflict], [off, on]), ([off, on], [conflict])):
            with self.assertRaisesRegex(ValueError, "other"):
                check(late + early, 811, 120)
        for bad in ([], [on], [off], [off, (1000, 811, 122, 4, WAKE)],
                    [off, (1000, 811, 150, 4, WAKE.replace(b"POWER_BUTTON", b"PLUGGED_IN"))],
                    [on, (1000, 811, 123, 4, SLEEP.replace(b"power_button", b"timeout"))],
                    [off, on, (1000, 811, 170, 4, SLEEP)]):
            with self.assertRaises(ValueError):
                check(bad, 811, 120)
        for server, start in ((810, 120), (811, 124)):
            with self.assertRaises(ValueError):
                check([off, on], server, start)

    def test_wake_frame_must_postdate_light_in_guest_boottime(self):
        check = runpy.run_path(str(here / "h4-input-check.py"))["after_light"]
        self.assertFalse(check(156.0495, 156050))
        self.assertFalse(check(156.050999, 156050))
        self.assertTrue(check(156.051, 156050))
        self.assertTrue(check(156.054, 156050))
        self.assertTrue(check(1, None))

    def test_two_pulses_require_live_blank_then_fresh_home_and_touch(self):
        call = probe["cycle"]
        button = Mock()
        status = Mock(return_value={"running": True})
        frame = Mock(side_effect=[7, 8, 9])
        def cmd(stream, action):
            if action == "query-status":
                return status()
            self.assertEqual(action, "system_powerdown")
            button()
        home, drawer = object(), object()
        touch = Mock(return_value={"match_ms": 400})
        def checkpoint(*, power=False, blank=False):
            if blank:
                self.assertEqual(button.call_count, 1)
                frame.assert_not_called()
                touch.assert_not_called()
                return
            self.assertTrue(power)
            self.assertEqual(button.call_count, 2)
            self.assertEqual(frame.call_count, 1)
            touch.assert_not_called()
        observe = Mock(side_effect=checkpoint)
        states = iter((BASE, BASE + OFF, BASE + OFF, BASE + OFF + ON, OFF + ENTER + EXIT + CLOCKS + ON))
        with patch.dict(call.__globals__, check_button=Mock()), patch("time.sleep"), patch("builtins.print"):
            data = call(None, None, cmd, lambda: next(states), lambda _: (6,),
                        frame, home, drawer, touch, {home: 1, drawer: 2}, 0, checkpoint=observe)
        self.assertEqual([c.kwargs for c in observe.call_args_list], [{"blank": True}, {"power": True}])
        self.assertEqual(button.call_count, 2)
        self.assertEqual([c.kwargs for c in frame.call_args_list], [{"restore_ms": 156050}, {}, {}])
        self.assertEqual([c.args for c in frame.call_args_list],
                         [("wakeHome", home, 6), ("wakeDrawer", drawer, 7), ("wakeReturn", home, 8)])
        self.assertEqual(touch.call_count, 2)
        self.assertEqual(data["off_interval_ms"], 3000)

    def test_no_second_pulse_if_blank_never_observed(self):
        call = probe["cycle"]
        command = Mock(return_value={"running": True})
        with (patch.dict(call.__globals__, check_button=Mock()),
              patch("time.monotonic", side_effect=[150, 159]),
              self.assertRaisesRegex(ValueError, "No virtual backlight")):
            call(None, None, command, lambda: BASE, None, None, None, None, None, None, 0)
        self.assertEqual([c.args[1] for c in command.call_args_list],
                         ["query-status", "system_powerdown"])

    def test_reject_guest_with_the_wrong_key(self):
        with patch("subprocess.check_output", side_effect=[
                "apple,j72t apple,s8003 apple,arm-platform linux,dummy-virt", "143"]):
            with self.assertRaises(ValueError):
                probe["check_button"](Path("/invalid"))

    def test_post_restore_frame_requires_ordered_pair_and_plausible_time(self):
        required = "VM wake frame after restore required\n"
        match = "VM wake frame after restore us 108443\n"
        text = PREFIX.replace("VM display blank", required + "VM display blank").replace(
            "VM battery icons", match + "VM battery icons") + json.dumps(TIMES)
        self.assertEqual(report(text)["home_commit_after_restore_us"], 108443)
        for bad in (text.replace(required, ""), text.replace(match, ""), match + text,
                    text.replace(match, "") + "\n" + match, text.replace("108443", "999"),
                    text.replace("108443", "990000"), required, match):
            with self.assertRaises(ValueError):
                report(bad)

    def test_camera_report_requires_both_observers_and_cycle(self):
        check = runpy.run_path(str(here / "report-j72t-vm.py"))["camera_guard"]
        marker = "VM Camera2 required\n"
        frame = "VM Camera2 launcher restored\n"
        event = "VM Camera2 zero devices handled\n"
        cycle = PREFIX + json.dumps(TIMES) + "\n"
        self.assertIsNone(check(cycle))
        self.assertEqual(check(marker + cycle + frame + event), "zero devices handled, launcher restored")
        for bad in (marker + frame + event, cycle + marker + event, marker + cycle + frame,
                    marker + cycle + event + frame, cycle + frame + event, marker + cycle + frame + event * 2):
            with self.assertRaises(ValueError):
                check(bad)

    def test_tablet_pcm_requires_unchanged_system_and_fresh_wake(self):
        check = runpy.run_path(str(here / "report-j72t-vm.py"))["silent_pcm"]
        stages = [
            "VM H4 bound tablet required", "VM silent PCM paced APEX verified",
            "VM selected AIDL Codec2 software store",
            "PASS VM-only system.img 1409286144 bytes, clean header and matching bound digest",
            "VM H4 bound tablet unchanged system verified",
            "VM tablet PCM without camera replacement required", "VM silent PCM required",
            "VM silent PCM speaker route verified",
            PREFIX.replace("VM display blank observed",
                           "VM wake frame after restore required\nVM display blank observed").replace(
                               "VM battery icons", "VM wake frame after restore us 127000\nVM battery icons")
            + json.dumps(TIMES),
            "VM SoundPool decoded Effect_Tick.ogg", "VM silent PCM playback verified",
        ]
        ok = "\n".join(stages)
        self.assertEqual(check(ok)["decoded_effect"], "Effect_Tick.ogg")
        spec = runpy.run_path(str(here / "h4-tablet-codec.py"))
        original = [stages[0], "VM bound Codec2 initrd verified " + spec["INITRD"],
                    "VM bound Codec2 vendor verified " + spec["PAIR"]["vendor.img"],
                    "VM silent PCM original APEX verified", *stages[3:-1],
                    "VM original audio retained warnings 0", stages[-1]]
        sample = "\n".join(original)
        self.assertEqual(check(sample)["audio_apex"], "original")
        apex = runpy.run_path(str(here / "build-h4-pcm-apex.py"))["BOUNDED"]
        counts = "VM PCM counters verified " + json.dumps(dict(start_ms=62000, stop_ms=64000,
                  request_ms=61980, complete_ms=62600, queued=98304, advanced=94208))
        bounded = [*original[:3], "VM silent PCM bounded APEX verified " + apex,
                   "VM silent PCM period multiplier verified 2",
                   *original[4:-2], "VM bounded audio retained warnings 0", counts, original[-1]]
        combined = "\n".join(bounded)
        self.assertEqual(check(combined)["counters"]["advanced"], 94208)
        repeat = ("VM silent PCM repeated playback required "
                  "1e2b2a4c30c4274d42ce5934fc870927575946a912645dd928b995e3c2f63e62")
        result = "VM PCM repeat verified " + json.dumps([
            dict(frames=48000, start_ms=68970, stop_ms=70024, request_ms=68990,
                 complete_ms=69990, queued=49152, advanced=49152),
            dict(frames=96000, start_ms=76980, stop_ms=79058, request_ms=77000,
                 complete_ms=79000, queued=98304, advanced=98304)])
        triple = "\n".join([*bounded[:5], repeat, *bounded[5:-1], result, bounded[-1]])
        self.assertEqual(len(check(triple)["repeat_counters"]), 2)
        marker = ("VM silent PCM stereo markers required "
                  "cb36a36e60d6e33859c997c36f1043fa581cb5d99086fbe7d2ed8017a6379c5b")
        marks = "VM PCM stereo verified " + json.dumps([[62000, 3, "123", 3032, 12032, 21032],
                [68970, 3, "456", 6032, 24032, 42032], [76980, 3, "789", 12032, 48032, 84032]])
        marked = triple.replace(repeat, marker).replace(result, result + "\n" + marks)
        self.assertEqual(check(marked)["stereo_markers"][1][2], "456")
        stream_tag = ("VM silent PCM continuous stream required "
                      "60368418257cb13d418fd3d8dc58391395acca76ef406eed65fcd2d006c65b44")
        continuous = "VM PCM stream verified " + json.dumps(dict(
            start_ms=85030, stop_ms=117130, request_ms=85005, complete_ms=117000,
            queued=1540096, advanced=1540096, blocks=128, errors=0, first=6032, last=1530032,
            frames=1536000, underruns=0, final=0, at_head=1520000,
            drained_ms=117100, presented=1536000, age_ms=4))
        timing = "VM PCM presentation verified " + json.dumps([
            dict(frames=n, request_ms=a, head_ms=b-80, at_head=n-4096, complete_ms=b, presented=n, age_ms=8)
            for n, a, b in ((24000, 61980, 62600), (48000, 68990, 69990), (96000, 77000, 79000))])
        streaming = marked.replace(marker, stream_tag).replace(marks, "\n".join((marks, timing, continuous)))
        streaming = streaming.replace("multiplier verified 2",
                                      "multiplier verified 4\nVM silent PCM period count verified 8")
        self.assertEqual(check(streaming)["streaming"]["blocks"], 128)
        self.assertEqual(check(streaming)["presentation"][0]["head_ms"], 62520)
        dma_pin = "VM silent PCM DMA required 05824c482999cc2c861d1d20933274d19dc7daeb57895232e3c09b9b5bc62dfa"
        dma = "VM PCM DMA verified " + json.dumps(
            dict(start_ms=85030, buffer=12288, period=2048, threshold=6144, primed=8192))
        short = streaming.replace("multiplier verified 4", "multiplier verified 3").replace(
            "period count verified 8", "period count verified 6\n" + dma_pin).replace(
            continuous, continuous + "\n" + dma)
        self.assertEqual(check(short)["dma"]["primed"], 8192)
        self.assertEqual(check(short)["dma_module"], dma_pin.split()[-1])
        old_pin = "90a3fb5b9921c686da9d5f27a0ebfff6148a379af892fe3694208a65aba64f0c"
        self.assertEqual(check(short.replace(dma_pin.split()[-1], old_pin))["dma_module"], old_pin)
        fine_dma = "VM PCM DMA verified " + json.dumps(
            dict(start_ms=85030, buffer=16384, period=1024, threshold=8192, primed=8192))
        fine = short.replace(dma, fine_dma).replace("multiplier verified 3", "multiplier verified 4").replace(
            "period count verified 6", "period count verified 16")
        self.assertEqual(check(fine)["dma"]["period"], 1024)
        clock = runpy.run_path(str(here / "build-h4-pcm-apex.py"))["CLOCKED"]
        clocked = fine.replace(apex, clock)
        self.assertIs(check(clocked)["clocked_writer"], True)
        self.assertEqual(check(clocked)["clocked_apex_sha256"], clock)
        self.assertNotIn("clocked_writer", check(fine))
        module = runpy.run_path(str(here / "check-h4-pcm.py"))["TIMING_MODULE"]
        record = "VM PCM refill verified " + json.dumps(dict(
            start_ms=85030, refills=374, longest_gap_us=110000, gap_end_us=190000,
            min_lead_frames=600, min_lead_at_us=135722, stop_gap_us=150000))
        timed = clocked.replace(dma_pin.split()[-1], module).replace(fine_dma, fine_dma + "\n" + record)
        self.assertEqual(check(timed)["refill_timing"]["refills"], 374)
        sync_pin = runpy.run_path(str(here / "check-h4-pcm.py"))["SYNC_MODULE"]
        sync = timed.replace(module, sync_pin) + "\nVM PCM driver records [(683, 85030, 117130, 1540096, 1540096)]"
        post = "\nVM PCM post-stop samples [[683,85030,1,0,0,765432]]"
        self.assertEqual(check(sync + post)["post_stop"]["peak_ns"], 765432)
        for broken in (sync, sync + post*2, sync + post.replace("683", "684"), sync + post.replace("85030", "85031")):
            with self.assertRaises(ValueError):
                check(broken)
        resume_pin = runpy.run_path(str(here / "build-h4-pcm-apex.py"))["RESUMED"]
        resumed = timed.replace(clock, resume_pin)
        self.assertEqual(check(resumed)["resume_credit_frames"], 4096)
        self.assertEqual(check(resumed)["clocked_apex_sha256"], resume_pin)
        reserve_dma = "VM PCM DMA verified " + json.dumps(
            dict(start_ms=85030, buffer=20480, period=1024, threshold=10240, primed=12288))
        reserve = resumed.replace(fine_dma, reserve_dma).replace(
            "period count verified 16", "period count verified 20").replace(
            "multiplier verified 4", "multiplier verified 5")
        self.assertEqual(check(reserve)["dma"]["primed"], 12288)
        audio = runpy.run_path(str(here / "build-h4-pcm-apex.py"))
        submitted = check(reserve.replace(resume_pin, audio["SUBMITTED"]))
        self.assertTrue(submitted["submitted_frames"])
        self.assertEqual(submitted["output_library_sha256"], audio["OUTPUT_LIB"])
        steady = check(reserve.replace(resume_pin, audio["STEADY"]))
        self.assertTrue(steady["submitted_frames"])
        self.assertEqual(steady["resume_credit_frames"], 0)
        self.assertEqual(steady["priming_frames"], 1024)
        self.assertEqual(steady["monopipe_sha256"], audio["STEADY_MONO"])
        probe = runpy.run_path(str(here / "check-h4-pcm.py"))["ACTIVE_PROBE"]
        active = reserve.replace(resume_pin, audio["STEADY"]).replace(stream_tag.split()[-1], probe)
        warm = active.replace("68970", "66190").replace("68990", "68690").replace(
            "49152", "179200").replace("6032, 24032, 42032", "130832, 148832, 166832")
        self.assertEqual(check(warm)["active_before_request_ms"], 2500)
        reprime = warm.replace(audio["STEADY"], audio["REPRIME"])
        candidate = check(reprime)
        self.assertEqual(candidate["resume_credit_limit_frames"], 1024)
        self.assertNotIn("resume_credit_frames", candidate)
        self.assertEqual(candidate["monopipe_sha256"], audio["REPRIME_MONO"])
        self.assertEqual(candidate["clocked_apex_sha256"], audio["REPRIME"])
        six = reprime.replace("period count verified 20", "period count verified 24").replace(
            "multiplier verified 5", "multiplier verified 6").replace("20480", "24576").replace("10240", "12288")
        self.assertEqual(check(six)["dma"]["buffer"], 24576)
        for broken in (six.replace("24576", "20480"), six.replace("multiplier verified 6", "multiplier verified 5"),
                       six.replace(audio["REPRIME"], audio["STEADY"]),
                       six.replace("period count verified 24", "period count verified 20"),
                       reserve.replace(resume_pin, audio["REPRIME"]),
                       reprime.replace(probe, stream_tag.split()[-1]),
                       reprime.replace(probe, "0" * 64),
                       reprime.replace(audio["REPRIME"], "0" * 64),
                       active, warm.replace(audio["STEADY"], audio["SUBMITTED"]),
                       warm.replace("130832, 148832, 166832", "6032, 24032, 42032"),
                       resumed.replace(resume_pin, audio["STEADY"]),
                       resumed.replace(resume_pin, audio["SUBMITTED"]),
                       reserve.replace(reserve_dma, fine_dma), reserve.replace(resume_pin, clock),
                       reserve.replace("multiplier verified 5", "multiplier verified 4"),
                       reserve.replace("period count verified 20", "period count verified 16"),
                       reserve.replace("12288", "8192"), clocked.replace(clock, resume_pin), timed.replace(record, ""), timed + "\n" + record, timed.replace(clock, apex),
                       timed.replace(module, dma_pin.split()[-1]), timed.replace("110000", "11"),
                       short.replace(apex, clock), streaming.replace(apex, clock),
                       clocked + "\nVM silent PCM bounded APEX verified " + apex,
                       fine.replace(apex, "0" * 64), fine.replace(dma_pin.split()[-1], old_pin), fine.replace(fine_dma, dma),
                       fine.replace("period count verified 16", "period count verified 8"),
                       fine.replace("multiplier verified 4", "multiplier verified 3"),
                       short.replace(dma_pin, ""), short.replace(dma, ""), short + "\n" + dma,
                       short.replace("05824c48", "00000000"), short.replace("12288", "16384"),
                       short.replace("multiplier verified 3", "multiplier verified 4"),
                       short.replace("period count verified 6", "period count verified 8"),
                       streaming + "\n" + dma):
            with self.assertRaises(ValueError):
                check(broken)
        for invalid in (streaming.replace(continuous, ""), streaming.replace(stream_tag, marker),
                        streaming.replace('"presented": 1536000', '"presented": -1'),
                        streaming.replace("drained_ms", "ignored"),
                        streaming.replace(timing, ""), streaming + "\n" + timing,
                        streaming.replace('"presented": 24000', '"presented": 23999'),
                        streaming.replace('"age_ms": 8', '"age_ms": -1'),
                        streaming.replace("multiplier verified 4", "multiplier verified 2"),
                        streaming.replace("period count verified 8", "period count verified 4"),
                        streaming.replace("1530032", "1530033"), streaming.replace(marks, ""),
                        streaming.replace("60368418", "00000000"), streaming + "\n" + continuous):
            with self.assertRaises(ValueError):
                check(invalid)
        for invalid in (marked.replace(marks, ""), marked.replace(marker, repeat),
                        marked + "\n" + marks, marked.replace("84032", "84033"),
                        marked.replace("cb36a36e", "00000000")):
            with self.assertRaises(ValueError):
                check(invalid)
        for invalid in (triple.replace(repeat, ""), triple.replace(result, ""), triple + "\n" + result,
                        triple.replace("96000", "48000"), triple.replace("77000", "76000"),
                        triple.replace("1e2b2a4c", "00000000"), triple.replace("68970", "true")):
            with self.assertRaises(ValueError):
                check(invalid)
        for invalid in (combined.replace(counts, ""), combined + "\n" + counts,
                        combined.replace("multiplier verified 2", "multiplier verified 1"),
                        combined.replace(apex, "0"*64), combined.replace("94208", "0"),
                        combined.replace("98304", "true"), sample + "\n" + counts,
                        combined.replace("warnings 0", "warnings 1")):
            with self.assertRaises(ValueError):
                check(invalid)
        for row in original:
            for invalid in (sample.replace(row, ""), sample + "\n" + row):
                with self.assertRaises(ValueError):
                    check(invalid)
        for bad in (sample + "\n" + stages[1], sample + "\n" + stages[2],
                    sample.replace("retained warnings 0", "retained warnings 1"),
                    sample.replace(spec["INITRD"], spec["tablet"]["INITRD"]),
                    sample.replace(spec["PAIR"]["vendor.img"], spec["tablet"]["PAIR"]["vendor.img"]),
                    sample.replace("VM wake frame after restore us 127000", ""),
                    sample + "\nVM Camera2 required", sample + "\nVM original audio diagnostic"):
            with self.assertRaises(ValueError):
                check(bad)
        for row in stages:
            for invalid in (ok.replace(row, ""), ok + "\n" + row):
                with self.assertRaises(ValueError):
                    check(invalid)
        for bad in (ok + "\nVM Camera2 required", ok.replace(stages[3], stages[3].replace("14", "15")),
                    ok.replace("VM wake frame after restore us 127000", ""),
                    ok.replace(stages[4] + "\n" + stages[5], stages[5] + "\n" + stages[4])):
            with self.assertRaises(ValueError):
                check(bad)

    def test_audio_requires_paced_package_and_complete_cycle(self):
        check = runpy.run_path(str(here / "report-j72t-vm.py"))["silent_pcm"]
        lines = ["VM silent PCM paced APEX verified", "VM silent PCM required",
                 "VM silent PCM speaker route verified", "VM silent PCM playback verified"]
        camera = ("VM Camera2 required\nVM Camera2 launcher restored\n"
                  "VM Camera2 zero devices handled\n")
        setup = PREFIX + json.dumps(TIMES) + "\n" + camera
        ok = "\n".join(lines)
        self.assertEqual(check(setup + ok), dict(rate_hz=48000, channels=2,
                                                frames=24000, route="virtual speaker"))
        self.assertIsNone(check(setup))
        for row in lines:
            with self.assertRaises(ValueError):
                check(setup + ok.replace(row, ""))
        selected = "VM selected AIDL Codec2 software store\n"
        decoded = "VM SoundPool decoded Effect_Tick.ogg\n"
        new = selected + setup + ok + "\n" + decoded
        self.assertEqual(check(new)["decoded_effect"], "Effect_Tick.ogg")
        for bad in (selected + setup + ok, setup + ok + "\n" + decoded, selected + decoded,
                    new + decoded, new + selected, decoded + setup + ok + "\n" + selected):
            with self.assertRaises(ValueError):
                check(bad)
        for bad in (camera + ok, ok, setup + ok + "\n" + lines[3], setup + "\n".join(reversed(lines))):
            with self.assertRaises(ValueError):
                check(bad)

    def test_require_each_observation(self):
        self.assertIsNone(report("VM display pacing check required"))
        self.assertEqual(report(PREFIX + json.dumps(TIMES)), TIMES)
        for bad in (PREFIX, PREFIX.replace("VM display blank observed\n", "") + json.dumps(TIMES),
                    PREFIX + json.dumps({**TIMES, "wakeDrawer_ms": None}),
                    PREFIX + json.dumps({**TIMES, "off_interval_ms": 1800}),
                    PREFIX + json.dumps({**TIMES, "home_ms": 250}),
                    PREFIX + json.dumps({**TIMES, "suspend_ms": 2200}),
                    PREFIX + json.dumps({**TIMES, "wakeReturn_ms": float("nan")}),
                    PREFIX + json.dumps(TIMES).replace("{", '{"home_ms": 222,')):
            with self.assertRaises(ValueError):
                report(bad)


if __name__ == "__main__":
    unittest.main()
