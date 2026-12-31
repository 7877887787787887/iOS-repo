"""Exercise VM-only HID evidence, policy selection and the status bar race."""
from hashlib import sha256
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
audit = runpy.run_path(str(here / "audit-h4-hid.py"))
inputs = runpy.run_path(str(here / "h4-input-check.py"))
country = audit["country"]


def events(read, pid):
    return b"".join(audit["PREFIX"] + f"read={read} pid={pid} country=00 path={path} end".encode()
                    for path in audit["paths"])


class InputTests(unittest.TestCase):
    def test_both_paths_and_reader_required(self):
        nodes, reads = events(0, 82), events(1, 838)
        self.assertEqual(country(838, nodes + reads, [])["country"],
                         dict.fromkeys(audit["paths"], "00"))
        for bad in (nodes, reads, nodes + nodes + reads, nodes + events(1, 81),
                    nodes + reads.replace(b"838", b"84", 1),
                    nodes + reads.replace(b"country=00", b"country=01"),
                    nodes + reads.replace(b"usb1", b"usb2"),
                    nodes + reads + audit["PREFIX"] + b"read="):
            with self.assertRaises(ValueError):
                country(838, bad, [])
        with self.assertRaises(ValueError):
            country(838, nodes + reads, [(0, 838, 10, 6, b"denied country")])

    def test_policy_pair(self):
        policy = runpy.run_path(str(here / "h4-wakeup-policy.py"))
        replace = policy["replacement"]
        wake = b"base" + policy["CIL"]
        hid = wake + policy["HID_CIL"]
        for key, sample in dict(BASE=b"base", COMPILED=b"ref", LABELED=wake, POLICY=b"wake",
                                INPUT_LABELS=hid, INPUT_POLICY=b"input").items():
            replace.__globals__[key] = sha256(sample).hexdigest()
        with tempfile.TemporaryDirectory() as tmp:
            artifact = Path(tmp) / "private"
            for selected, source, binary in [(True, hid, b"input"), (False, wake, b"wake")]:
                artifact.write_bytes(binary)
                self.assertEqual(replace(b"base", b"ref", artifact, hid=selected), (source, binary))
                with self.assertRaises(ValueError):
                    replace(b"base", b"ref", artifact, hid=not selected)
            with self.assertRaises(ValueError):
                replace(b"base", b"bad", artifact, hid=True)

    def test_wallpaper_cannot_pass_battery_test(self):
        wait = inputs["waiting_for_status"]
        frame = bytes(384 * 512 * 3)
        self.assertFalse(wait("home", frame))
        with patch("hashlib.sha256") as digest:
            digest.return_value.hexdigest.return_value = (
                "d77814960c7458025282e0a274783a527d615791873b3c0a4bb24ef4d596b111")
            self.assertTrue(wait("home", frame))
            digest.assert_called_once_with(frame[:14 * 1152])
            self.assertFalse(wait("homeFiles", frame))
            self.assertFalse(wait("home", frame[:-1]))
        with self.assertRaises(ValueError):
            inputs["check_power_icon"]("home", frame)


if __name__ == "__main__":
    unittest.main()
