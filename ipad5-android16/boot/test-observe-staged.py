"""Regression tests for cold-entry observation and the timed Orchard return."""
import runpy
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
from contextlib import redirect_stdout
import io
import tempfile

HERE = Path(__file__).parent
observer = runpy.run_path(str(HERE / "observe-staged.py"))
decoder = runpy.run_path(str(HERE / "read-vm-logd.py"))


def event(tag, message, seq=1997):
    data = b"\x04" + tag + b"\x00" + message + b"\x00"
    return decoder["HEADER"].pack(1000, 551, 551, seq, 220, 1000, len(data)) + data


class StartupTests(unittest.TestCase):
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

    def test_return_does_not_prove_android_completion(self):
        wanted = observer["milestones"](False, False)
        self.assertTrue({"Orchard kernel", "Orchard init"} <= wanted)
        self.assertFalse({"boot completed", "virtual display"} & wanted)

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
             patch("runpy.run_path", return_value={"records": fixture_rows}):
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
            with patch("runpy.run_path", return_value={"records": Mock(
                    side_effect=[decoder["records"](event(b"SurfaceFlinger", b"Enter boot animation")),
                                 decoder["records"](later)])}), \
                 patch("time.sleep", return_value=None), \
                 patch("time.monotonic", side_effect=range(200)):
                observer["observe"](ram, 90, True, True, follow_home=True)
            self.assertIn("observed Launcher3 activity displayed via logd", out.getvalue())


if __name__ == "__main__":
    unittest.main()
