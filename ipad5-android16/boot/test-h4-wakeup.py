"""Image-free checks for the H4 wakeup labels and evidence."""
import hashlib
from pathlib import Path
import runpy
import tempfile
import unittest

here = Path(__file__).resolve().parent
audit = runpy.run_path(str(here / "audit-h4-wakeup.py"))
policy = runpy.run_path(str(here / "h4-wakeup-policy.py"))
check = audit["check"]
prefix = audit["PREFIX"]
nodes = b"".join(prefix + f"node={i} path={path} end\0".encode()
                 for i, path in audit["EXPECTED"].items())
reads = b"".join(prefix + f"read={i} pid=511 end\0".encode() for i in range(5))
service = (1000, 511, 13400, 4, b"automatic system suspend enabled")


class Wakeup(unittest.TestCase):
    def test_labels(self):
        self.assertEqual(len(policy["CIL"].splitlines()), 4)
        for i, line in enumerate(policy["CIL"].splitlines(), 1):
            self.assertEqual(line, f'(genfscon sysfs "{audit["EXPECTED"][i]}" '
                             '(u object_r sysfs_wakeup ((s0) (s0))))'.encode())
            self.assertIn(f"/wakeup{i}\"".encode(), line)
        self.assertNotIn(b"allow", policy["CIL"])

    def test_measured_sleep(self):
        mark = audit["SLEEP"]
        clocks = b"\xff\xff?J72VM DWI clocks elapsed=2690 active=660 end\0"
        trace = (mark + b"active=105000000 sleep=2031000000 irq=44 result=0 end\0" +
                 mark + b"time pid=511 end\0" + mark + b"reason pid=511 irq=44 end\0" + clocks)
        proof = audit["sleep_stats"](trace, 511)
        self.assertEqual(proof["wake_irq"], 44)
        self.assertEqual(proof["backlight_sleep_ms"], 2030)
        for bad in (trace + clocks, trace + trace, trace.replace(b"=44", b"=0"),
                    trace.replace(b"irq=44", b"irq=45", 1), trace.replace(b"result=0", b"result=-1"),
                    trace.replace(b"active=660", b"active=680"), trace.replace(b"time pid=511", b"time pid=512"),
                    trace.replace(b"reason pid=511", b"reason pid=512"), trace.replace(mark, b"")):
            with self.assertRaises(ValueError):
                audit["sleep_stats"](bad, 511)

    def test_identity(self):
        got = check(nodes + reads, [service])
        self.assertEqual(got["confirmed_name_reads"], [0, 1, 2, 3, 4])
        for bad in ([], [service, (1000, 512, 20000, 4, b"startup")],
                    [(0, *service[1:])], [service, (1000, 511, 100, 6, b"Permission denied")],
                    [(1000, 511, 5, 6, b"Error opening wakeup1/name")]):
            with self.assertRaises(ValueError):
                check(nodes + reads, bad)

    def test_actual_read_required(self):
        for bad in (reads, nodes, nodes + reads.replace(b"511", b"510", 1),
                    nodes + nodes + reads, nodes.replace(b"usb1", b"usb2") + reads,
                    nodes + reads.replace(b"read=4", b"read=1"),
                    nodes + reads.replace(prefix, b""), nodes + reads + prefix + b"read=3 pid="):
            with self.assertRaises(ValueError):
                check(bad, [service])

    def test_source_and_compiler_pins(self):
        fixture = runpy.run_path(str(here / "h4-wakeup-policy.py"))
        replace = fixture["replacement"]
        expected = (b"base", b"original", b"base" + fixture["CIL"], b"changed")
        for key, sample in zip(("BASE", "COMPILED", "LABELED", "POLICY"), expected):
            replace.__globals__[key] = hashlib.sha256(sample).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "private"
            artifact.write_bytes(expected[-1])
            self.assertEqual(replace(*expected[:2], artifact), expected[2:])
            with self.assertRaises(ValueError):
                replace(b"wrong", expected[1], artifact)
            with self.assertRaises(ValueError):
                replace(expected[0], b"wrong", artifact)
            artifact.write_bytes(b"wrong")
            with self.assertRaises(ValueError):
                replace(*expected[:2], artifact)


if __name__ == "__main__":
    unittest.main()
