"""Offline checks for VM overlays and screen observation. No guest required."""
import contextlib
import io
from pathlib import Path
import runpy
import struct
import unittest
from unittest.mock import Mock, patch

from capture import Input, encode, latest_power
from overlay_tables import OVERLAY_ID, SIGNATURE, scan, targets
from tablet import point, request, tap

watch = runpy.run_path(str(Path(__file__).with_name("watch-preview.py")))
SLEEP = b"00000022 12.000 677 680 I PowerManagerService: Going to sleep due to timeout (uid 1000)"
WAKE = b"00000023 15.000 677 680 I PowerManagerService: Waking up from Asleep"


def table(name, apk, rid, reverse=True):
    data = SIGNATURE + bytes(16)
    for field in (b"/system/" + apk, b"/vendor/overlay/J72tVm" + name.encode() + b".apk", b"", b""):
        data += struct.pack("<I", len(field)) + field + bytes(-len(field) % 4)
    data += struct.pack("<9I", 0, 1, 0, 0, 0, int(reverse), 0, rid, OVERLAY_ID)
    return data + (struct.pack("<II", OVERLAY_ID, rid) if reverse else b"")


class GuestTest(unittest.TestCase):
    def test_tablet_bounds_and_release(self):
        for x, y in [(-1, 0), (1536, 0), (0, -1), (0, 2048)]:
            send = Mock()
            with self.assertRaises(ValueError):
                tap(send, x, y)
            send.assert_not_called()
        for x, y in [(0, 0), (560, 1836), (1535, 2047)]:
            events = point(x, y)
            self.assertEqual([e["data"]["axis"] for e in events], ["x", "y"])
            self.assertEqual([e["data"]["value"] * size // 32768
                              for e, size in zip(events, (1536, 2048))], [x, y])
        packets = []
        with patch("tablet.time.sleep", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                tap(packets.append, 560, 1836)
        self.assertEqual(packets[0][:-1], point(560, 1836))
        self.assertEqual(packets[0][-1], {"type": "btn", "data": {"button": "touch", "down": True}})
        self.assertEqual(packets[1], [{"type": "btn", "data": {"button": "touch", "down": False}}])

    def test_qmp_ignores_async_events_and_reports_command_failure(self):
        stream = Mock()
        stream.readline.side_effect = [b'{"event":"STOP"}', b'{"return":{"running":false}}',
                                       b'{"error":{"desc":"invalid input"}}']
        self.assertFalse(request(stream, "query-status")["running"])
        with self.assertRaisesRegex(RuntimeError, "invalid input"):
            request(stream, "input-send-event", events=[])

    def test_sleep_fault_same_pid_and_multiple_samples(self):
        sleep = SLEEP.decode()
        snapshot = ("00000023 12.480 677 789 W system_server: Long monitor contention with owner "
                    "android.display at com.android.server.wm.AbsAppSnapshotController.lambda")
        renderer = "00000024 13.000 677 799 I ANGLE: Version 2, Renderer (Vulkan (SwiftShader Device))"
        denied = ("00000025 13.250 677 677 W RenderThread: type=1400 avc: denied { execmem } "
                  "scontext=u:r:system_server:s0 permissive=0")
        fatal = "00000026 13.276 677 800 F libc: Fatal signal 11 (SIGSEGV) in tid 800, pid 677 (system_server)"
        exit_line = "00000027 20.100 300 300 E Zygote: Exit zygote because system server (pid 677) has terminated"
        first = [renderer, snapshot, sleep, renderer.replace(" 677 ", " 123 ")]
        second = [denied, fatal, exit_line, fatal.replace(" 677 800 ", " 999 800 "), snapshot]
        records, home = set(), set()
        watch["collect_events"](second, records, home)
        watch["collect_events"](first, records, home)
        timeline = list(watch["server_timeline"](records))
        self.assertEqual([row.split()[3] for row in timeline], [
            "sleep-request", "snapshot-contention", "swiftshader", "execmem-denied", "server-crash", "server-exit"])
        self.assertTrue(all("pid=677 " in row for row in timeline))
        self.assertIn("+1276ms", timeline[4])
        faults = watch["milestones"]([denied, fatal, exit_line, fatal], set())
        self.assertEqual(list(faults.values()), [denied, fatal, exit_line])

    def test_no_sleep_or_unrelated_renderer_is_inconclusive(self):
        noise = "00000001 1.000 121 123 I ANGLE: Renderer (Vulkan (SwiftShader Device))"
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            records, home = set(), set()
            watch["collect_events"]([noise], records, home)
            watch["report_events"](records, home)
        self.assertIn("Sleep regression untested", output.getvalue())
        self.assertNotIn("swiftshader", output.getvalue())

    def test_audio_errors_are_separate_from_launcher_and_crash_events(self):
        records = [
            "00001288 1.0 450 479 E AHAL_StreamPrimary: setConnectedDevices: J72s endpoint discovery failed: -19",
            "00001442 1.1 456 456 E APM_AudioPolicyManager: Default device AUDIO_DEVICE_OUT_SPEAKER is unreachable",
            "00028398 2.0 648 1697 E AudioSystem: Function: listAudioPorts Line: 1861 Failed",
            "00028407 2.1 648 1697 W AudioManager: updateAudioPortCache: listAudioPorts failed",
            "00028408 2.2 648 1697 D AudioManager: listAudioPorts succeeded",
        ]
        seen = set()
        self.assertEqual(watch["milestones"](records, seen),
                         {"audio-route-error": records[1], "audio-port-error": records[3]})
        self.assertEqual(watch["milestones"](records, seen), {})
        jni = "00028409 2.3 648 1597 E AudioSystem-JNI: AudioSystem::listAudioPorts error -19"
        self.assertEqual(watch["milestones"]([jni], seen), {"audio-port-error": jni})

    def test_home_profile_is_separate(self):
        recovery = targets("startup-previews-off")
        home = targets("home-trial")
        self.assertEqual(set(home) - set(recovery), {"home"})
        self.assertEqual(home["home"], (b"framework-res.apk", 0x0111013D))
        entry = table("home", *home["home"])
        self.assertEqual(scan(entry, home), {"home"})
        self.assertFalse(scan(entry, recovery))
        self.assertFalse(scan(entry, targets("previews-off")))

    def test_request_and_lock_screen_are_not_home(self):
        events = watch["milestones"]([
            "00000011 12.111 650 715 I ActivityTaskManager: Displayed com.android.settings/.FallbackHome",
            "00000012 13.110 650 715 I ActivityTaskManager: START u0 {cat=[android.intent.category.HOME] "
            "cmp=com.android.launcher3/.uioverrides.QuickstepLauncher}",
            "00000013 14.001 650 715 W ActivityTaskManager: Activity pause timeout for ActivityRecord{"
            "u0 com.android.launcher3/.uioverrides.QuickstepLauncher}",
            "00000014 15.002 1673 1673 I KeyguardTransitionRepository: FINISHED transition: "
            "TransitionStep(from=OFF, to=LOCKSCREEN, value=1.0)",
            "00000015 16.000 650 715 I ActivityTaskManager: Displayed com.android.launcher3/.SettingsActivity",
        ], set())
        self.assertEqual(set(events), {"home-request", "keyguard", "launcher-delay"})

    def test_keyguard_during_launch_is_separate_from_power_sleep(self):
        start = ("00000010 12.990 650 715 I ActivityTaskManager: START u0 {cat=[android.intent.category.HOME] "
                 "cmp=com.android.launcher3/.uioverrides.QuickstepLauncher}")
        setup = ("00000011 13.335 901 902 D KeyguardViewMediator: updateActivityLockScreenState("
                 "true, false, setupLocked - keyguard service enabled)")
        token = "00000012 13.435 650 715 D WindowManager: Create SleepToken: tag=keyguard, displayId=0"
        state = ("00000013 13.436 650 715 D ActivityTaskManager: Top Process State changed to "
                 "PROCESS_STATE_TOP_SLEEPING")
        taskbar = ("00000014 44.231 2029 2029 D TaskbarManager: recreateTaskbarForDisplay: "
                   "creating taskbar displayId=0 isDefaultDisplay=true")
        records, home = set(), set()
        watch["collect_events"]([taskbar, state, token, token.replace("displayId=0", "displayId=01")],
                                records, home)
        watch["collect_events"]([start, setup, token], records, home)
        self.assertFalse(records)
        rows = list(watch["home_timeline"](home))
        self.assertEqual([row.split()[2] for row in rows], [
            "home-request", "keyguard-setup=true", "keyguard-token", "top-state=TOP_SLEEPING", "taskbar-create"])
        self.assertIn("+446ms", rows[3])
        self.assertIn("+31241ms", rows[4])

    def test_keyguard_hidden_still_requires_launcher_display(self):
        setup = ("00000011 13.335 901 902 D KeyguardViewMediator: updateActivityLockScreenState("
                 "false, false, setupLocked - keyguard service enabled)")
        displayed = "00000012 14.100 650 715 I ActivityTaskManager: Displayed com.android.launcher3/.QuickstepLauncher"
        records, home = set(), set()
        watch["collect_events"]([setup, displayed.replace("QuickstepLauncher", "SettingsActivity")], records, home)
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            watch["report_events"](records, home)
        self.assertIn("keyguard-setup=false", output.getvalue())
        self.assertIn("No QuickstepLauncher display recorded", output.getvalue())
        watch["collect_events"]([displayed], records, home)
        self.assertIn("launcher-displayed", list(watch["home_timeline"](home))[-1])

    def test_tables(self):
        old = targets("previews-off")
        new = targets("startup-previews-off")
        self.assertEqual(set(new) - set(old), {"minimum"})
        self.assertEqual(new["minimum"], (b"framework-res.apk", 0x010E00D8))
        for name, pair in new.items():
            with self.subTest(name=name):
                self.assertEqual(scan(table(name, *pair), new), {name})
                self.assertEqual(scan(table(name, *pair, False), new), {name})
        original = b"".join(table(name, *pair) for name, pair in old.items())
        self.assertEqual(scan(original, new), set(old))
        self.assertEqual(scan(original + table("minimum", *new["minimum"]), new), set(new))

    def test_bad_map(self):
        expected = targets("startup-previews-off")
        apk, rid = expected["minimum"]
        valid = table("minimum", apk, rid)
        for data in [valid[:-1], valid[:-4] + bytes(4), table("minimum", apk, rid + 1),
                     table("minimum", b"SystemUI.apk", rid), SIGNATURE + bytes(16) + b"\xff" * 4]:
            self.assertFalse(scan(data, expected))

    def test_passive_by_default(self):
        sock = Mock()
        for black in (0, 3):
            Input().send(sock, True, black, bool(black))
        sock.sendall.assert_not_called()

    def test_wake_once_even_after_lost_reply(self):
        sock = Mock()
        sock.recv.return_value = b""
        action = Input(wake_once=True)
        for args in ((False, 2, True), (True, 1, True), (True, 2, None), (True, 2, False)):
            action.send(sock, *args)
        sock.sendall.assert_not_called()
        with self.assertRaises(IOError):
            action.send(sock, True, 2, True)
        action.send(sock, True, 3, True)
        sock.sendall.assert_called_once_with(b"system_powerdown\n")

    def test_ordered_sleep(self):
        self.assertTrue(latest_power([SLEEP]))
        self.assertFalse(latest_power([WAKE, SLEEP, SLEEP]))
        self.assertIsNone(latest_power([b"Going to sleep due to timeout"]))
        self.assertFalse(latest_power([SLEEP.replace(b"timeout", b"power_button")]))
        self.assertTrue(latest_power([b"00000026 20.000 677 680 I PowerGroup: Sleeping power group "
                                      b"(groupId=0, uid=1000, reason=timeout)..."]))

    def test_truncated_frame(self):
        with self.assertRaises(ValueError):
            encode(b"P6\n1536 2048\n255\nabc")

    def test_black_frame(self):
        count = 1536 * 2048 * 3
        png, zeroes = encode(b"P6\n1536 2048\n255\n" + bytes(count))
        self.assertEqual(zeroes, count)
        self.assertEqual(struct.unpack_from(">II", png, 16), (384, 512))

    def test_fault_after_display(self):
        display = "00000012 20.100 123 456 I ActivityTaskManager: Displayed com.android.launcher3/.QuickstepLauncher"
        fatal = "00000030 45.878 123 789 F libc: Fatal signal 11 (SIGSEGV)"
        samples = [[display], [display, SLEEP.decode()], [display, fatal]]
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            watch["observe"](lambda: bool(samples), lambda n: samples.pop(0), lambda _: None)
        self.assertEqual(output.getvalue().count("launcher 00000012"), 1)
        self.assertIn("power 00000022", output.getvalue())
        self.assertIn("fault 00000030", output.getvalue())


if __name__ == "__main__":
    unittest.main()
