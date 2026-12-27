"""Offline tests for the J72t prerequisite checks. No host devices are opened."""
import gzip
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import io
from pathlib import Path
import runpy
import struct
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

check = runpy.run_path(str(Path(__file__).with_name("check-ram-boot.py")))
MIB = 1 << 20


def ext4():
    block = bytearray(4096)
    block[1080:1084] = b"\x53\xef\x01\x00"
    struct.pack_into("<I", block, 1028, 1)
    struct.pack_into("<I", block, 1048, 2)
    return block


class TrialChecks(unittest.TestCase):
    def test_separate_vendor_stage(self):
        hashes = {"system.img": "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae",
                  "vendor.img": "c9700ebe1593d5c888fbe0347a6203b5174db5d8af4a951a53c6ba63f201a439"}
        self.assertEqual(check["stage_name"](hashes), "j72t-android-stage-5a8935f7")
        hashes["vendor.img"] = "1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d"
        self.assertEqual(check["stage_name"](hashes), "j72t-android-stage-5a8935f7-1a98dccd")
        hashes["vendor.img"] = "../bad"
        with self.assertRaises(ValueError):
            check["stage_name"](hashes)

    def test_orchard_ram_inventory(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            inspect = check["orchard_ram_conflicts"]
            with self.assertRaises(ValueError):
                inspect(root)
            (root / "class/nvme").mkdir(parents=True)
            (root / "module").mkdir()
            self.assertEqual(inspect(root), [])
            check["check_restart_source"](inspect(root))
            with self.assertRaisesRegex(ValueError, "nvme0"):
                check["check_restart_source"](["nvme0"])
            with self.assertRaisesRegex(ValueError, "powervr"):
                check["check_restart_source"](["powervr"])
            for name in ("class/nvme/nvme0", "module/powervr", "module/apple_aop", "module/apple_vxd"):
                (root / name).mkdir()
            self.assertEqual(inspect(root), ["nvme0", "powervr", "apple_vxd", "apple_aop"])

    def test_capture_rechecks_live_state_before_emitting_any_bytes(self):
        tool = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))
        capture = tool["capture"]
        files = {name: name.encode() for name in tool["FILES"]}
        boot = Mock(return_value={"compatible": b"test"})
        banks = Mock(return_value=[(0, 64 * MIB)])
        handoff = Mock()
        checks = dict(boot_properties=boot, memory_banks=banks, check_handoff=handoff)
        with patch.dict(capture.__globals__, read_installation=lambda: files, checks=checks):
            with redirect_stdout(io.StringIO()):
                tool["inspect_orchard"]()
            for operation in (boot, banks, handoff):
                operation.side_effect = ValueError("live check failed")
                with self.subTest(operation=operation), redirect_stdout(io.TextIOWrapper(io.BytesIO())) as out, \
                        redirect_stderr(io.StringIO()) as err:
                    with self.assertRaisesRegex(ValueError, "live check failed"):
                        capture()
                    out.flush()
                    self.assertEqual(out.buffer.getvalue(), b"")
                    self.assertEqual(err.getvalue(), "")
                operation.side_effect = None
            with redirect_stdout(io.TextIOWrapper(io.BytesIO())) as out, redirect_stderr(io.StringIO()) as err:
                capture()
                out.flush()
                data = out.buffer.getvalue()
                self.assertTrue(data.startswith(b"PK"))
                self.assertEqual(err.getvalue().splitlines(), ["Private capture SHA-256 " + tool["sha"](data)])
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    self.assertEqual({name: archive.read(name) for name in archive.namelist()}, files)

    def test_inspection_does_not_emit_capture(self):
        inspect = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))["inspect_orchard"]
        installed = Mock(return_value={"binding": b"private-partition-data"})
        boot = Mock(return_value={"compatible": b"test"})
        banks = Mock(return_value=[(0, 64 * MIB)])
        handoff = Mock()
        callbacks = dict(boot_properties=boot, memory_banks=banks, check_handoff=handoff)
        with patch.dict(inspect.__globals__, read_installation=installed, checks=callbacks), \
                redirect_stdout(io.StringIO()) as out:
            inspect()
            installed.assert_called_once_with()
            boot.assert_called_once_with("/sys/firmware/fdt")
            banks.assert_called_once_with(Path("/proc/device-tree"), boot.return_value)
            handoff.assert_called_once_with()
            self.assertNotIn("private-partition-data", out.getvalue())
            self.assertIn("unverified", out.getvalue())
            banks.side_effect = ValueError("Invalid reservation")
            with self.assertRaisesRegex(ValueError, "Invalid reservation"):
                inspect()
            handoff.assert_called_once_with()

    def test_read_only_handoff_checks(self):
        with tempfile.TemporaryDirectory() as tmp, patch("shutil.which", return_value="/usr/bin/kexec") as utility:
            proc, sysroot = Path(tmp) / "proc", Path(tmp) / "sys"
            enabled = proc / "sys/kernel/kexec_load_disabled"
            state = sysroot / "kernel/kexec/loaded"
            for path in (enabled, state):
                path.parent.mkdir(parents=True)
                path.write_text("0\n")
            config = proc / "config.gz"
            config.write_bytes(gzip.compress(b"CONFIG_KEXEC_FILE=y\n"))
            verify = check["check_handoff"]
            verify(proc, sysroot)
            utility.assert_called_once_with("kexec")
            state.write_text("1\n")
            with self.assertRaisesRegex(ValueError, "already staged"):
                verify(proc, sysroot)
            state.unlink()
            (sysroot / "kernel/kexec_loaded").write_text("0\n")
            verify(proc, sysroot)
            utility.return_value = None
            with self.assertRaisesRegex(ValueError, "Missing kexec utility"):
                verify(proc, sysroot)
            enabled.write_text("1\n")
            with self.assertRaisesRegex(ValueError, "unavailable"):
                verify(proc, sysroot)
            enabled.write_text("0\n")
            config.write_bytes(gzip.compress(b"# CONFIG_KEXEC_FILE is not set\n"))
            with self.assertRaisesRegex(ValueError, "unavailable"):
                verify(proc, sysroot)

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
                if suffix.isdigit():
                    (root / ("nvme0n" + suffix) / "nsid").write_text(suffix)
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
            (root / "nvme0n3/nsid").write_text("1")
            with self.assertRaisesRegex(ValueError, "ambiguous"):
                check["check_layout"](root)
            (root / "nvme0n1/nsid").write_text("3")
            with self.assertRaisesRegex(ValueError, "layout"):
                check["check_layout"](root)
            for i in range(1, 4):
                (root / f"nvme0n1p{i}").rename(root / f"nvme0n3p{i}")
            self.assertEqual(check["check_layout"](root), (259, 3))
            self.assertEqual(check["orchard_namespace"](root), "nvme0n3")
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
            pcie = dt / "soc/pcie@610000000"
            pcie.mkdir(parents=True)
            values = {
                **{root / field: struct.pack(">I", 2) for root in (dt, hmb.parent)
                   for field in ("#address-cells", "#size-cells")},
                hmb.parent / "ranges": b"",
                pcie / "compatible": b"apple,s8003-pcie\0",
                pcie / "apple,nvme-hmb": struct.pack(">I", 93),
                hmb / "phandle": struct.pack(">I", 93),
                bank / "device_type": b"memory\0",
                dt / "compatible": b"apple,j72t\0apple,s8003\0",
                bank / "reg": struct.pack(">QQ", 0x800000000, 512 * MIB),
                hmb / "no-map": b"",
                hmb / "reg": struct.pack(">QQ", 0x820000000, 18 * MIB),
            }
            for path, data in values.items():
                path.write_bytes(data)
            original = {path.relative_to(dt).as_posix(): data for path, data in values.items()}
            self.assertEqual(check["memory_banks"](dt, original), [(0x800000000, 0x820000000)])
            check["check_memory"](dt, 32 * MIB, original)
            for path in (pcie / "status", hmb / "status", bank / "status", hmb / "reusable"):
                path.write_bytes(b"disabled\0")
                with self.subTest(path=path), self.assertRaisesRegex(ValueError, "Inactive|Reusable"):
                    check["memory_banks"](dt, original)
                path.unlink()
            for handle in (b"", bytes(4), b"\xff" * 4, bytes(8)):
                changed = dict(original)
                for path in (pcie / "apple,nvme-hmb", hmb / "phandle"):
                    path.write_bytes(handle)
                    changed[path.relative_to(dt).as_posix()] = handle
                with self.assertRaisesRegex(ValueError, "reservation link"):
                    check["memory_banks"](dt, changed)
            for path in (pcie / "apple,nvme-hmb", hmb / "phandle"):
                path.write_bytes(values[path])
            changed = dict(original)
            changed["reserved-memory/nvme-hmb@0/reg"] = struct.pack(">QQ", 0x830000000, 18 * MIB)
            with self.assertRaisesRegex(ValueError, "properties differ"):
                check["check_memory"](dt, 32 * MIB, changed)
            with self.assertRaisesRegex(ValueError, "No RAM bank"):
                check["check_memory"](dt, 513 * MIB, original)
            for path, wrong in (
                (pcie / "apple,nvme-hmb", struct.pack(">I", 94)),
                (pcie / "compatible", b"other\0"),
                (dt / "#address-cells", struct.pack(">I", 1)),
                (hmb.parent / "ranges", bytes(16)),
                (bank / "device_type", b"reserved\0"),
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
