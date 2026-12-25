"""Offline tests for the J72t prerequisite checks. No host devices are opened."""
import hashlib
import io
from pathlib import Path
import runpy
import struct
import tempfile
import unittest

check = runpy.run_path(str(Path(__file__).with_name("check-ram-boot.py")))
MIB = 1 << 20


def ext4():
    block = bytearray(4096)
    block[1080:1084] = b"\x53\xef\x01\x00"
    struct.pack_into("<I", block, 1028, 1)
    struct.pack_into("<I", block, 1048, 2)
    return block


class TrialChecks(unittest.TestCase):
    def test_bound_image(self):
        data = ext4()
        digest = hashlib.sha256(data).hexdigest()
        check["verify_image"](io.BytesIO(data), digest, "system.img")
        data[-1] ^= 1
        with self.assertRaisesRegex(ValueError, "digest differs"):
            check["verify_image"](io.BytesIO(data), digest, "system.img")

    def test_header(self):
        for index, value in [(1080, 0), (1082, 3), (1082, 0), (1120, 4), (1048, 4), (1028, 2)]:
            with self.subTest(index=index, value=value), self.assertRaises(ValueError):
                data = ext4()
                data[index] = value
                check["check_ext4"](data, len(data), "vendor.img")
        with self.assertRaises(ValueError):
            check["check_ext4"](bytes(1084), 1084, "vendor.img")

    def test_manifest(self):
        one = b"0" * 64 + b"  system.img\n"
        two = b"1" * 64 + b"  vendor.img\n"
        self.assertEqual(check["manifest"](one + two)["vendor.img"], "1" * 64)
        for data in (one, one + one + two, two + one.replace(b"system", b"../system"), two[:-1]):
            with self.assertRaises(ValueError):
                check["manifest"](data)

    def test_ramdisk_pin(self):
        with self.assertRaisesRegex(ValueError, "digest"):
            check["verified_bytes"](b"wrong ramdisk", check["INITRD"], "initrd")

    def test_partition_binding(self):
        sb = ext4()[1024:2048]
        sb[104:120] = bytes(range(16))
        digest = hashlib.sha256(sb[104:120]).hexdigest().encode()
        check["check_binding"](sb, digest + b"\n")
        sb[110] ^= 1
        with self.assertRaisesRegex(ValueError, "binding mismatch"):
            check["check_binding"](sb, digest)
        with self.assertRaisesRegex(ValueError, "header"):
            check["check_binding"](sb[:120], digest)

    def test_partition_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for suffix in ("1", "1p1", "1p2", "1p3", "2", "3", "4", "5", "6", "7"):
                (root / ("nvme0n" + suffix)).mkdir()
            part = root / "nvme0n1p3"
            fields = {"start": "94799872", "size": "155199488", "dev": "259:3",
                      "uevent": "PARTNAME=omarchy-a"}
            for name, value in fields.items():
                (part / name).write_text(value)
            self.assertEqual(check["check_layout"](root), (259, 3))
            for name in ("start", "size", "uevent"):
                (part / name).write_text("incorrect")
                with self.assertRaisesRegex(ValueError, "Wrong Omarchy"):
                    check["check_layout"](root)
                (part / name).write_text(fields[name])
            (root / "nvme0n8").mkdir()
            with self.assertRaisesRegex(ValueError, "layout"):
                check["check_layout"](root)

    def test_live_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            dt = Path(tmp)
            bank = dt / "memory@800000000"
            bank.mkdir()
            hmb = dt / "reserved-memory/nvme-hmb@0"
            hmb.mkdir(parents=True)
            values = {
                dt / "compatible": b"apple,j72t\0apple,s8003\0",
                bank / "reg": struct.pack(">QQ", 0x800000000, 512 * MIB),
                hmb / "no-map": b"",
                hmb / "reg": struct.pack(">QQ", 0x820000000, 18 * MIB),
            }
            for path, data in values.items():
                path.write_bytes(data)
            original = {path.relative_to(dt).as_posix(): data for path, data in values.items()}
            check["check_memory"](dt, 32 * MIB, original)
            changed = dict(original)
            changed["reserved-memory/nvme-hmb@0/reg"] = struct.pack(">QQ", 0x830000000, 18 * MIB)
            with self.assertRaisesRegex(ValueError, "properties differ"):
                check["check_memory"](dt, 32 * MIB, changed)
            with self.assertRaisesRegex(ValueError, "No RAM bank"):
                check["check_memory"](dt, 513 * MIB, original)
            for path, wrong in (
                (dt / "compatible", b"apple,j72s\0apple,s8000\0"),
                (bank / "reg", struct.pack(">QQ", 0x800000000, 0)),
                (bank / "reg", struct.pack(">QQ", (1 << 64) - 1, MIB)),
                (hmb / "no-map", b"invalid"),
                (hmb / "reg", bytes(16)),
                (hmb / "reg", struct.pack(">QQ", 0x810000000, 18 * MIB)),
                (hmb / "reg", struct.pack(">QQ", 0x820000000, 17 * MIB)),
                (hmb / "reg", bytes(15)),
            ):
                with self.subTest(path=path, wrong=wrong), self.assertRaises(ValueError):
                    path.write_bytes(wrong)
                    changed = dict(original)
                    changed[path.relative_to(dt).as_posix()] = wrong
                    check["check_memory"](dt, 32 * MIB, changed)
                path.write_bytes(values[path])


if __name__ == "__main__":
    unittest.main()
