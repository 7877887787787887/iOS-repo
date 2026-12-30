"""Check the read-only API class flag parser using synthetic DEX map fragments."""
from pathlib import Path
import runpy
import struct
import unittest

audit = runpy.run_path(str(Path(__file__).with_name("check-h4-home.py")))
flags = audit["class_flags"]


def sample():
    data = bytearray(160)
    # Three class defs, the middle class has the interesting member list.
    struct.pack_into("<I", data, 52, 112)
    struct.pack_into("<I", data, 96, 3)
    struct.pack_into("<IIII", data, 112, 1, 0xf000, 1, 128)
    struct.pack_into("<IIII", data, 128, 20, 0, 16, 19)
    data[144:148] = bytes([0, 2, 0x21, 5])
    return data


class HiddenApi(unittest.TestCase):
    def test_framework_policy_scope(self):
        definitions = {"LX;": ([], ["missing()V"]),
                       "LY;": ([], ["normal:I", "blocked()V", "other()V"]),
                       "LZ;": (["LY;"], ["present:I"])}
        refs = {"LX;->missing()V", "LY;->normal:I", "LY;->blocked()V",
                "LY;->other()V", "LZ;->blocked()V", "LZ;->present:I"}
        scan = audit["blocked_members"]
        self.assertEqual(scan(sample(), definitions, refs), {"LY;->blocked()V"})
        self.assertFalse(scan(sample(), definitions, refs - {"LY;->blocked()V"}))
        corrupt = sample()
        corrupt[145] = 128
        with self.assertRaises(ValueError):
            scan(corrupt, definitions, refs)

    def test_direct_constructor_only(self):
        owner = audit["MANAGER"].encode()
        site = b"|0021: invoke-direct {v0}, " + owner + b".<init>:()V // method@1234"
        header = b"|[012c] test.Class.run:()V"
        unrelated = [site, header, site.replace(b"direct", b"virtual"),
                     site.replace(b"()V", b"(I)V"), site.replace(owner, b"Lother;")]
        self.assertEqual(audit["direct_calls"](unrelated), {})
        self.assertEqual(audit["direct_calls"]([header, site, site.replace(b"direct", b"direct/range")]),
                         {"test.Class.run:()V": 2})

    def test_member_order_and_domain_bits(self):
        self.assertEqual(flags(sample(), 3, 1, 3), [0, 2, 1])
        self.assertEqual(flags(sample(), 3, 2, 1), [5])

    def test_bad_boundaries(self):
        for change in ((52, 159), (96, 5), (112, 0x7fffffff), (116, 0xf001),
                       (120, 2), (124, 158), (128, 80), (136, 15), (136, 19), (140, 17)):
            data = sample()
            struct.pack_into("<I", data, *change)
            with self.subTest(change=change), self.assertRaises(ValueError):
                flags(data, 3, 1, 3)
        for data in (sample()[:110], sample()[:147]):
            with self.assertRaises(ValueError):
                flags(data, 3, 1, 3)

    def test_absent_or_unknown_flags(self):
        with self.assertRaises(ValueError):
            flags(sample(), 3, 0, 1)
        for value in (8, 15, 64, 128):
            data = sample()
            data[145] = value
            with self.assertRaises(ValueError):
                flags(data, 3, 1, 3)


if __name__ == "__main__":
    unittest.main()
