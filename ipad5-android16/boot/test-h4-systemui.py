"""Synthetic logd and path checks for the independent H4 SystemUI probe."""
from pathlib import Path
import runpy
import unittest

probe = runpy.run_path(str(Path(__file__).with_name("check-h4-systemui.py")))
header = probe["entries"].__globals__["HEADER"]


def record(tag, text, seq, pid=65, uid=1000):
    data = b"\x04" + tag + b"\0" + text + b"\0"
    return header.pack(uid, pid, pid, seq, 0, 0, len(data)) + data


class SystemUI(unittest.TestCase):
    def test_bind_process_start_to_service_completion(self):
        am, timing = b"ActivityManager", b"SystemUIBootTiming"
        started = b"Start proc 120:com.android.systemui/u0a1 for service"
        completed = b"StartServices took to complete: 546ms"
        a = record(am, started, 4)
        b = record(timing, completed, 10, 120, 10001)
        self.assertEqual(probe["confirm"](a + b + a + b), 546)
        for bad in (a, b, a + b[:-1], a + record(timing, completed, 3, 120),
                    a + record(timing, completed, 10, 121),
                    a + record(timing, b"Other" + completed, 10, 120),
                    record(am, started, 4, uid=10001) + b,
                    a + b + record(am, b"Process com.android.systemui has died", 14),
                    a + b + record(am, b"ANR in com.android.systemui", 14),
                    a + b + record(am, started, 11)):
            with self.assertRaises(ValueError):
                probe["confirm"](bad)

    def test_reject_unrelated_directory(self):
        for name in ("/dev/shm", "/tmp/j72t-staged-aaaaaaaa", "/dev/shm/j72t-staged-"):
            with self.assertRaises(ValueError):
                probe["inspect"](Path(name))


if __name__ == "__main__":
    unittest.main()
