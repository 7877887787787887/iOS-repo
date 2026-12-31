"""Image-free checks for the optional virtual power supply test."""
from pathlib import Path
import runpy
import subprocess
import unittest

here = Path(__file__).parent
probe = runpy.run_path(str(here / "check-h4-power.py"))
report = runpy.run_path(str(here / "report-j72t-vm.py"))
decode = runpy.run_path(str(here / "read-vm-logd.py"))
prepare = runpy.run_path(str(here / "staged-software-display.py"))["prepare"]
verify = probe["verify"]


def sample(i, uid=2000, priority=4, seq=None, replace=None):
    deadline, fields = probe["EXPECTED"][i]
    msg = b"%d.70 " % deadline + fields
    if replace:
        msg = msg.replace(*replace)
    data = bytes([priority]) + b"J72VMPower\0" + msg + b"\0"
    return decode["HEADER"].pack(uid, 9, 9, seq or i + 1, 0, 0, len(data)) + data


def check(data):
    verify(decode["text_entries"](data, b"J72VMPower"))


class Power(unittest.TestCase):
    def test_reordered_pages_and_retained_copies(self):
        check(b"".join(sample(i) for i in (2, 3, 0, 1, 3)))

    def test_reject_missing_stale_wrong_or_untrusted_samples(self):
        for row in (b"", sample(1, uid=1000), sample(1, priority=5), sample(1)[:-1],
                    sample(1, seq=4), sample(1, seq=6), sample(1) + sample(1, seq=7),
                    sample(1, replace=(b"60.70", b"65.00")),
                    sample(1, replace=(b"500000 ", b"0 ")),
                    sample(1, replace=(b"false true", b"true false"))):
            with self.assertRaises(ValueError):
                check(sample(0) + row + sample(2) + sample(3))

    def test_paired_power_requires_an_intact_stream(self):
        read = probe["paired"]
        first = [next(decode["text_entries"](sample(i, seq=i*4+1), b"J72VMPower")) for i in range(4)]
        second = [(uid, pid+1, seq+1, level, msg) for uid, pid, seq, level, msg in first]
        result = read(first + first, second[::-1])
        self.assertEqual(result, dict(primary=4, copy=4, uptime_s=[34.7, 60.7, 90.7, 120.7]))
        for i in range(4):
            a, b = first[:i] + first[i+1:], second[:i] + second[i+1:]
            self.assertEqual(read(a, second)["primary"], 3)
            self.assertEqual(read(first, b)["copy"], 3)
            with self.assertRaises(ValueError):
                read(a, second[:3])
        for bad in (second[:2], first, second + first[:1],
                    [(*second[0][:4], second[0][4].replace(b"34.70", b"34.71")), *second[1:]],
                    [(0, *second[0][1:]), *second[1:]],
                    [(*second[0][:2], 3, *second[0][3:]), second[0], *second[2:]],
                    [(*second[0][:2], 15, *second[0][3:]), *second[1:]]):
            with self.assertRaises(ValueError):
                read(first, bad)

    def test_only_service_checked_profiles(self):
        with self.assertRaisesRegex(ValueError, "requires service checks"):
            prepare(None, None, None, power_probe=True)

    def test_reject_blank_home_indicators(self):
        check_icon = runpy.run_path(str(here / "h4-input-check.py"))["check_power_icon"]
        for name in ("home", "leave2", "fileexit", "homeFiles"):
            with self.assertRaises(ValueError):
                check_icon(name, bytes(384*512*3))

    def test_report_requires_complete_proof(self):
        start = "VM synthetic power required\n"
        icons = "VM battery icons verified offline charging unplugged\n"
        end = icons + "VM synthetic power verified offline USB AC unplugged\n"
        validate = report["synthetic_power"]
        self.assertIsNone(validate("VM startup services required"))
        self.assertEqual(validate(start + end), ["offline", "USB", "AC", "unplugged"])
        for bad in (start, end, start + end[len(icons):], start + start + end, end + start, start + end + end,
                    start + end.replace(" USB", "")):
            with self.assertRaises(ValueError):
                validate(bad)
        with self.assertRaises(ValueError):
            report["service_timing"](start + end)

    def test_sampler_reads_dumpsys_and_rejects_frozen_data(self):
        script = (here / "sample-h4-power.sh").read_text()
        self.assertNotIn("cmd battery", script)
        script = (script.replace("34 60 90 120", "34")
                  .replace("read -r now rest < /proc/uptime", "now=34.10")
                  .replace("/system/bin/dumpsys battery", 'printf "%s\\n" "$1"')
                  .replace("/system/bin/log -p i -t J72VMPower ", "echo primary ")
                  .replace("/system/bin/log -p i -t J72VMPowerCopy ", "echo copy "))
        names = ("AC powered", "USB powered", "Wireless powered", "Dock powered",
                 "Max charging current", "Max charging voltage", "Charge counter",
                 "status", "health", "present", "level", "voltage", "temperature")
        fields = probe["EXPECTED"][0][1].decode().split()
        dump = "\n".join(f"  {k}: {v}" for k, v in zip(names, fields))
        def run(data):
            return subprocess.run(["sh", "-c", script, "probe", data],
                                  capture_output=True, text=True, timeout=3)
        self.assertEqual([s.split() for s in run(dump).stdout.splitlines()],
                         [[tag, "34.10", *fields] for tag in ("primary", "copy")])
        frozen = run("  (UPDATES STOPPED -- use 'reset' to restart)\n" + dump)
        self.assertNotEqual(frozen.returncode, 0)
        self.assertFalse(frozen.stdout)


if __name__ == "__main__":
    unittest.main()
