"""Image-free tests for the Android-to-DWI brightness check."""
from pathlib import Path
import runpy
import subprocess
import unittest

here = Path(__file__).parent
probe = runpy.run_path(str(here / "check-h4-lights.py"))
report = runpy.run_path(str(here / "report-j72t-vm.py"))["virtual_backlight"]
prepare = runpy.run_path(str(here / "staged-software-display.py"))["prepare"]

MESSAGES = (b"1 95.21 0.5 0.5", b"2 107.24 0.2 0.2",
            b"3 123.25 0.8 0.8", b"4 139.33 0.5 0.5")
ENTRIES = [(2000, 15 + i, i + 100, 4, msg + b" 191") for i, msg in enumerate(MESSAGES)]
KERNEL = b"".join(b"\xff\xff?J72VM DWI slot=%d sec=%d uid=1000 pid=191 level=%d end\0"
                  % (i, when, level) for i, (when, level) in enumerate(
                      ((5, 990), (103, 402), (119, 1578), (135, 990))))

verify = probe["verify"]


class Backlight(unittest.TestCase):
    def test_requires_combined_mode(self):
        with self.assertRaisesRegex(ValueError, "requires VM power"):
            prepare(None, None, None, lights_probe=True)

    def test_scale_and_restore(self):
        self.assertEqual(probe["dwi"](1.0), 1973)
        self.assertEqual(verify(ENTRIES[::-1] + ENTRIES, KERNEL), [990, 402, 1578, 990])

    def test_independent_readback_copies(self):
        paired = runpy.run_path(str(here / "check-h4-power.py"))["paired_records"]
        a = [(uid, pid, seq * 2, level, msg) for uid, pid, seq, level, msg in ENTRIES]
        b = [(uid, pid+12, seq+1, level, msg) for uid, pid, seq, level, msg in a]
        for rows, other in [(a, b), (a[1:], b), (a, b[:-1])]:
            selected, counts = paired(rows, other)
            self.assertEqual(counts, [len(rows), len(other)])
            self.assertEqual(verify(selected, KERNEL), [990, 402, 1578, 990])
        for one, two in [(a[1:], b[:-1]), (a, a), (a, b[:2]), (a, b[1:] + [(*b[0][:4], b"bad")]),
                         (b, a), (a, b[1:] + [(1000, *b[0][1:])])]:
            with self.assertRaises(ValueError):
                paired(one, two)

    def test_reject_missing_stale_and_wrong_writer(self):
        for damaged in (b"", KERNEL[:-5], KERNEL + KERNEL, KERNEL.replace(b"uid=1000", b"uid=2000"),
                        KERNEL.replace(b"pid=191", b"pid=18", 1), KERNEL.replace(b"slot=2", b"slot=1"),
                        KERNEL.replace(b"103", b"101"), KERNEL.replace(b"135", b"140"),
                        KERNEL.replace(b"1578", b"1973"), KERNEL.replace(b"990", b"988", 1)):
            with self.assertRaises(ValueError):
                verify(ENTRIES, damaged)

    def test_reject_missing_and_inconsistent_display_manager(self):
        for one in [[], [ENTRIES[1]], [(1000, 1, 100, 4, MESSAGES[0] + b" 191")],
                    [(2000, 1, 101, 4, MESSAGES[0] + b" 191")],
                    [(2000, 1, 100, 4, MESSAGES[0] + b" 192")], [(2000, 1, 100, 4, b"1 95.21 0.5 0.7 191")],
                    [(2000, 1, 100, 4, b"1 98.10 0.1 0.1 191")], [(2000, 1, 100, 4, b"1 94.99 0.5 0.5 191")]]:
            with self.assertRaises(ValueError):
                verify(one + ENTRIES[1:], KERNEL)

    def test_report(self):
        prefix = ("VM synthetic power required\nVM virtual backlight required\n"
                  "VM battery icons verified offline charging unplugged\n"
                  "VM synthetic power verified offline USB AC unplugged\n")
        end = "VM virtual backlight writer verified 990 402 1578 990\n"
        self.assertIsNone(report(""))
        self.assertEqual(report(prefix + end)["restored"], 990)
        for bad in (prefix, end, prefix + end + end, prefix + end.replace("990", "1980"),
                    prefix + end.replace("402", "400"), prefix + end.replace("990", "989", 1),
                    prefix.replace("VM synthetic power required\n", "") + end):
            with self.assertRaises(ValueError):
                report(bad)

    def test_display_script_restores_on_failure(self):
        script = (here / "sample-h4-lights.sh").read_text()
        self.assertNotIn("/sys/", script)
        self.assertNotIn("su ", script)
        script = (script.replace("/system/bin/cmd", "fake_display")
                  .replace("/system/bin/log", "echo")
                  .replace("/system/bin/pidof android.hardware.light-service.j72s", "echo 191")
                  .replace("read -r now rest < /proc/uptime", "now=150.01"))
        stubs = """
sleep() { :; }
fake_display() {
    [ "$1" = display ] || exit 7
    case "$2" in
        get-brightness) echo "$level" ;;
        set-brightness)
            echo "$3" >&2
            if [ "$3" = "$fail" ]; then return 1; fi
            level="$3" ;;
        *) exit 7 ;;
    esac
}
level=0.5
"""
        def run(fail, flag="j72t-kvm-lights"):
            return subprocess.run(["sh", "-c", "fail=" + fail + "\n" + stubs + script, "probe", flag],
                                  capture_output=True, text=True, timeout=3)
        self.assertEqual(run("", "other").returncode, 2)
        complete = run("")
        self.assertEqual(complete.returncode, 0)
        self.assertEqual(complete.stderr.split(), ["0.2", "0.8", "0.5"])
        rows = complete.stdout.splitlines()
        self.assertEqual(len(rows), 8)
        self.assertEqual(rows[::2], [row.replace("J72VMDwiCopy", "J72VMLight") for row in rows[1::2]])
        failed = run("0.8")
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(failed.stderr.split(), ["0.2", "0.8", "0.5"])


if __name__ == "__main__":
    unittest.main()
