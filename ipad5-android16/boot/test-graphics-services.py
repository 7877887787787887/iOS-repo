"""Synthetic Bionic property and logd records, including conflicting copies."""
import runpy
from pathlib import Path
import unittest

here = Path(__file__).parent
decoder = runpy.run_path(str(here / "read-vm-logd.py"))
audit = runpy.run_path(str(here / "audit-graphics-services.py"))


def prop(key, value, counter=0):
    raw = counter.to_bytes(3, "little") + bytes([len(value)]) + value.ljust(92, b"\0") + key + b"\0"
    return raw + b"\0" * (-len(raw) % 4)


def fixture(*, counter=0, state=b"running", uid=1000, duplicate=False, extra=b""):
    buf = bytearray()
    for index, (service, tag) in enumerate(audit["SERVICES"].items()):
        pid = 660 if duplicate else 660 + index
        buf.extend(prop(b"init.svc." + service, state, counter))
        buf.extend(prop(b"init.svc_debug_pid." + service, str(pid).encode()))
        buf.extend(prop(b"ro.boottime." + service, b"6100000000"))
        msg = b"\x04" + tag + b"\0test\0"
        buf.extend(decoder["HEADER"].pack(uid, pid, pid, 10+index, 1, 0, len(msg)))
        buf.extend(msg)
        buf.extend(bytes(-len(buf) % 4))
    return bytes(buf) + extra


class ServiceCheck(unittest.TestCase):
    def test_matching_copies(self):
        data = fixture()
        self.assertEqual(audit["check"](data + data, decoder)["vendor.hwcomposer-3"], (661, 6100000000))

    def test_conflicts(self):
        for raw in (b"", fixture(counter=1), fixture(counter=2), fixture(state=b"stopped"),
                    fixture(uid=0), fixture(duplicate=True),
                    fixture(extra=prop(b"init.svc_debug_pid.surfaceflinger", b"400"))):
            with self.assertRaises(ValueError):
                audit["check"](raw, decoder)


if __name__ == "__main__":
    unittest.main()
