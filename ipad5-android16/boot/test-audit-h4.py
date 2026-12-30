"""Isolated negative controls for the private launch audit. No real images needed."""
import io
import hashlib
from contextlib import redirect_stdout
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
from unittest.mock import patch
import zipfile

audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))


def header(machine=183):
    result = bytearray(64)
    result[:6] = b"\x7fELF\x02\x01"
    struct.pack_into("<H", result, 18, machine)
    return bytes(result)


class Package(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_mount_names(self):
        parse = audit["mount_name"]
        self.assertEqual(parse(b"\x0a\x07foo.bar\x10\x01"), "foo.bar")
        for invalid in (b"", b"\x0a\x07foo", b"\x0a\x03../", b"\x0a\x04a..b", b"\x12\x03a.b"):
            with self.assertRaises(ValueError):
                parse(invalid)

    def test_system_server_inputs(self):
        module = runpy.run_path(str(Path(__file__).with_name("h4-app-art.py")))
        inventory = module["server_inventory"]
        sample = {name: name.encode() for name in module["SERVER"]}
        pins = {name: (len(data), hashlib.sha256(data).hexdigest()) for name, data in sample.items()}
        with patch.dict(inventory.__globals__, SERVER=pins):
            for name, data in sample.items():
                (self.root / name).write_bytes(data)
            self.assertEqual(len(inventory(self.root)), 3)
            path = self.root / "services.odex"
            path.write_bytes(b"x" * len(sample[path.name]))
            with self.assertRaisesRegex(ValueError, "digest mismatch"):
                inventory(self.root)
            path.unlink()
            with self.assertRaisesRegex(ValueError, "bundle"):
                inventory(self.root)
            path.symlink_to(self.root / "services.vdex")
            with self.assertRaisesRegex(ValueError, "artifact"):
                inventory(self.root)
        with self.assertRaisesRegex(ValueError, "private H4 system copy"):
            module["stage"](self.root / "system.img", self.root, server=True)

    def test_guest_paths(self):
        for name in ("system", "vendor", "apex"):
            (self.root / name).mkdir()
        (self.root / "vendor/device").touch()
        (self.root / "system/a").symlink_to("/vendor/device")
        link = self.root / "system/b"
        link.symlink_to("a")
        with redirect_stdout(io.StringIO()):
            audit["links"](self.root)
        link.unlink()
        link.symlink_to("/etc/passwd")
        with self.assertRaisesRegex(ValueError, "Unresolved link"):
            audit["links"](self.root)
        link.unlink()
        link.symlink_to("b")
        with self.assertRaisesRegex(ValueError, "Link loop"):
            audit["links"](self.root)

    def test_unmatched_abi(self):
        p = self.root / "test.apk"
        for abi in ("armeabi-v7a", "x86", "../"):
            with zipfile.ZipFile(p, "w") as z:
                z.writestr("lib/" + abi + "/libfoo.so", header())
            with self.assertRaises(ValueError):
                audit["apk_libraries"](p, self.root / "out")

    def test_bpf_and_native_not_interchangeable(self):
        for machine in (183, 247, 62):
            p = self.root / "test"
            p.write_bytes(header(machine))
            for bpf in (False, True):
                if machine == (247 if bpf else 183):
                    self.assertTrue(audit["elf"](p, bpf=bpf))
                else:
                    with self.assertRaisesRegex(ValueError, "architecture"):
                        audit["elf"](p, bpf=bpf)

    def test_unsigned_structure_and_crc(self):
        p = self.root / "test.apk"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("classes.dex", b"fixture-data")
        with self.assertRaisesRegex(ValueError, "manifest"):
            audit["verify_archive"](p)
        with zipfile.ZipFile(p, "a") as z:
            z.writestr("AndroidManifest.xml", b"fake")
        audit["verify_archive"](p)
        p.write_bytes(p.read_bytes().replace(b"fixture-data", b"corrupt-data"))
        with self.assertRaisesRegex(ValueError, "Bad archive"):
            audit["verify_archive"](p)

    def test_invalid_library_entries(self):
        p = self.root / "test.apk"
        for name in ("lib/armeabi-v7a/x.so", "lib/x86_64/x.so", "lib/arm64-v8a/../x.so",
                     "lib/arm64-v8a/x.so"):
            with zipfile.ZipFile(p, "w") as z:
                z.writestr(name, header(62))
            with self.assertRaises(ValueError):
                audit["apk_libraries"](p, self.root / "out")

    def test_bad_segment_or_provider(self):
        fn = audit["dependencies"]
        for offset, alignment, library, reason in (
                ("0x0", "0x1000", "a.so", "alignment"),
                ("0x1", "0x4000", "a.so", "alignment"),
                ("0x0", "0x4000", "b.so", "Unresolved")):
            report = f" LOAD {offset} 0x4000 0x0 0x1 0x1 R {alignment}\n (NEEDED) [{library}]"
            with patch.dict(fn.__globals__, cmd=lambda *args: report), redirect_stdout(io.StringIO()):
                with self.assertRaisesRegex(ValueError, reason):
                    fn(self.root, [self.root / "a.so"], {})

    def test_missing_and_cyclic_drivers(self):
        (self.root / "a.ko").touch()
        (self.root / "modules.load").write_text("a.ko\n")
        for name, reason in (("absent", "Missing"), ("a", "cycle")):
            (self.root / "modules.dep").write_text(
                f"/vendor/lib/modules/a.ko: /vendor/lib/modules/{name}.ko\n")
            with self.assertRaisesRegex(ValueError, reason):
                audit["modules"](self.root)


if __name__ == "__main__":
    unittest.main()
