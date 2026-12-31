"""Negative and positive checks for the fixed KVM CPU test."""
from pathlib import Path
import runpy
import tempfile
import unittest

probe = runpy.run_path(str(Path(__file__).with_name("h4-vm-frequency.py")))


class Frequency(unittest.TestCase):
    def test_host_policy(self):
        files = {"scaling_driver": "cpufreq-dt", "scaling_governor": "performance",
                 "affected_cpus": "0 1 2 3", "scaling_cur_freq": "2500000",
                 "scaling_max_freq": "2500000", "stats/total_trans": "3",
                 "stats/time_in_state": "1500000 200\n2500000 50\n"}
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            policy = root / "policy0"
            (policy / "stats").mkdir(parents=True)
            for name, value in files.items():
                (policy / name).write_text(value)
            self.assertEqual(probe["snapshot"](root)[:4], [2500000, 3, 50, 200])
            for name, bad in [("scaling_governor", "schedutil"), ("affected_cpus", "0 1"),
                              ("scaling_cur_freq", "1500000"), ("stats/time_in_state", "1500000 20"),
                              ("stats/time_in_state", "2500000 50\n2500000 10")]:
                (policy / name).write_text(bad)
                with self.assertRaises(ValueError):
                    probe["snapshot"](root)
                (policy / name).write_text(files[name])
            (root / "policy1").mkdir()
            with self.assertRaises(ValueError):
                probe["snapshot"](root)

    def test_host_residency(self):
        begin = [2500000, 9, 120, 5, 1.0]
        end = [2500000, 9, 420, 5, 4.0]
        self.assertEqual(probe["verify"](begin, end), 3.0)
        for i, bad in enumerate([1500000, 11, 300, 10, 0]):
            value = list(end)
            value[i] = bad
            with self.assertRaises(ValueError):
                probe["verify"](begin, value)

    def test_guest_registration_needs_matching_kernel_message(self):
        check = probe["registered"]
        row = b"\xff\xff?J72VM fixed KVM policy 2500000 kHz for two virtual CPUs"
        self.assertTrue(check(row, 2500000))
        self.assertFalse(check(row[3:], 2500000))
        for invalid in (row + row, row[:-3], row.replace(b"2500000", b"2400000")):
            with self.assertRaises(ValueError):
                check(invalid, 2500000)

    def test_monitor_needs_successful_boot(self):
        check = probe["monitor"]
        ok = (1000, 88, 65, 4, b"Stopping periodic cpuset reading on boot complete")
        self.assertEqual(check(88, [ok, ok], []), 65)
        for cpu, registry in [([], []), ([(1000, 90, *ok[2:])], []),
                              ([ok, (1000, 88, 66, 6, b"Failed to read CPU info")], []),
                              ([ok], [(1000, 88, 12, 6, b"No service published for: dropbox")])]:
            with self.assertRaises(ValueError):
                check(88, cpu, registry)


if __name__ == "__main__":
    unittest.main()
