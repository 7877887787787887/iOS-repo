import hashlib
import json
import subprocess
import tarfile
import tempfile
import unittest
from pathlib import Path

import j72t_dfu as tool


def hashes(folder):
    items = {p.relative_to(folder).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
             for p in folder.rglob("*") if p.is_file() and p != folder / "SHA256SUMS"}
    (folder / "SHA256SUMS").write_text("".join(f"{v}  {k}\n" for k, v in items.items()))
    return items


class TestHost(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

    def test_usb(self):
        with self.assertRaises(ValueError):
            tool.probe(self.base)
        d = self.base / "1-2"
        d.mkdir()
        (d / "idVendor").write_text("05ac")
        (d / "idProduct").write_text("1227")
        for bad in ("CPID:8000 BDID:12", "CPID:8003 BDID:10", "CPID:8003",
                    "CPID:8003 CPID:8000 BDID:12"):
            (d / "serial").write_text(bad)
            with self.assertRaises(ValueError):
                tool.probe(self.base)
        (d / "serial").write_text("CPID:8003 BDID:12")
        tool.probe(self.base)
        (d / "idProduct").write_text("1014")
        with self.assertRaises(ValueError):
            tool.probe(self.base)

    def test_archive(self):
        root = self.base / "export"
        kernel = root / "kernel"
        first = root / "first-stage-inputs"
        kernel.mkdir(parents=True)
        first.mkdir()
        subprocess.run(["dtc", "-I", "dts", "-O", "dtb", "-o", kernel / "s8003-j72t.dtb"],
                       input=b'/dts-v1/; / { compatible = "apple,j72t", "apple,s8003"; };', check=True)
        for name in ("Image.gz", "candidate.config", "modules.tar.gz", "kernel-release.txt"):
            (kernel / name).write_text(name)
        storage = first / "early-storage"
        modules = storage / "lib/modules/7.3.0-rc1_16k"
        modules.mkdir(parents=True)
        (modules / "modules.softdep").touch()
        (modules / "modules.load").write_text("nvme-core.ko\nnvme.ko\n")
        with tarfile.open(kernel / "j72t-internal-nvme-overlay.tar.gz", "w:gz") as archive:
            archive.add(storage, arcname=".")
        k = hashes(kernel)
        (root / "ui-check.json").write_text(json.dumps(dict(
            scope="images", errors=[], firmware_link_and_labels_checked=True)))
        (root / "init").write_bytes(b"\x7fELF\x02\x01" + bytes(12) + b"\xb7\0")
        staged_init = first / "android-init.input"
        staged_init.write_bytes((root / "init").read_bytes())
        (root / "system.img").write_bytes(b"mock system")
        (root / "vendor.img").write_bytes(b"mock vendor")
        parts = hashes(root)
        report = dict(board="apple,j72t", transport="internal-nvme", kernel_artifacts=k,
                      init_sha256=parts["init"], system_sha256=parts["system.img"],
                      vendor_sha256=parts["vendor.img"],
                      storage_overlay_sha256=k["j72t-internal-nvme-overlay.tar.gz"])
        (first / "first-stage-inputs.json").write_text(json.dumps(report))
        hashes(first)
        hashes(root)
        out = self.base / "test.tar"
        tool.stage(root, out)
        with tarfile.open(out) as archive:
            self.assertIn("j72t-inputs/kernel/Image.gz", archive.getnames())
            softdep = (modules / "modules.softdep").relative_to(root).as_posix()
            self.assertEqual(archive.getmember("j72t-inputs/" + softdep).size, 0)
        with self.assertRaises(FileExistsError):
            tool.stage(root, out)
        for path, data, message in (
            (staged_init, b"different init", "Mixed first-stage init"),
            (modules / "modules.load", b"nvme.ko\n", "Mixed early storage"),
            (modules / "modules.load", b"", "Missing or empty"),
        ):
            with self.subTest(message=message):
                original = path.read_bytes()
                path.write_bytes(data)
                hashes(first)
                hashes(root)
                with self.assertRaisesRegex(ValueError, message):
                    tool.verify(root)
                path.write_bytes(original)
        hashes(first)
        hashes(root)
        (root / "vendor.img").write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            tool.verify(root)
        hashes(root)
        with self.assertRaisesRegex(ValueError, "Mixed vendor"):
            tool.verify(root)

    def test_paths(self):
        (self.base / "link").symlink_to("/etc/hostname")
        for path in ("link", "../outside", "/absolute", "foo//bar"):
            with self.assertRaises(ValueError):
                tool.checked(self.base, path)
