"""Offline checks for the J72t diagnostic export."""
from pathlib import Path
import runpy
import stat
import tempfile
import unittest
import warnings
import zipfile


export = runpy.run_path(str(Path(__file__).with_name("export-h4-search.py")))
startup = runpy.run_path(str(Path(__file__).with_name("export-h4-startup.py")))
panel = runpy.run_path(str(Path(__file__).with_name("export-h4-panel.py")))


class SearchPackage(unittest.TestCase):
    def test_panel_keeps_device_boot_assets(self):
        old = panel["prior"]["inventory"]()
        new = panel["inventory"]()
        self.assertEqual(list(new), list(old))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"trial/SHA256SUMS", "trial/images.sha256", "trial/initrd",
                          "pair/system.img", "pair/vendor.img"})
        self.assertEqual(panel["STAGE"], "j72t-android-stage-38fa239f-0ed6a871")
        self.assertEqual(new["trial/SHA256SUMS"], (470, panel["LIST"]))
        for key in ("pair/system.img", "pair/vendor.img"):
            self.assertEqual(new[key][0], old[key][0])

    def test_panel_and_vm_share_only_the_composer_from_the_vm_vendor_update(self):
        vm = runpy.run_path(str(Path(__file__).with_name("h4-vm-pacing.py")))
        composer, vendor, ram = vm["TASKBAR"]["panel"]
        self.assertEqual(panel["COMPOSER"], composer)
        self.assertNotEqual(panel["VENDOR"], vendor)
        self.assertNotEqual(panel["INITRD"], ram)
        self.assertNotEqual(panel["SYSTEM"], vm["DOCK_SYSTEM"])
        self.assertNotEqual(composer, vm["TASKBAR"]["keyboard"][0])

    def test_panel_rejects_mixed_inputs_before_publishing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mixed = root / "mixed.zip"
            with zipfile.ZipFile(mixed, "x") as archive:
                for name in panel["prior"]["inventory"]():
                    archive.writestr(panel["prior"]["PREFIX"] + name, b"")
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                panel["verify"](mixed)
            composer = root / "composer"
            composer.write_bytes(bytes(319240))
            with self.assertRaisesRegex(ValueError, "Unexpected content"):
                panel["build"](mixed, root, composer, root / "out.zip")
            self.assertFalse((root / "out.zip").exists())
            with self.assertRaises(ValueError):
                panel["pressure"](b"ro.lmk.delay_monitors_until_boot=true\n")

    def test_startup_preserves_device_files(self):
        old, new = export["inventory"](), startup["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"trial/SHA256SUMS", "trial/images.sha256", "trial/initrd", "pair/system.img"})
        self.assertEqual(new["pair/system.img"][0], old["pair/system.img"][0])
        self.assertEqual(startup["STAGE"], "j72t-android-stage-e37230ab-6164a6b7")
        self.assertEqual(set(startup["FILES"]), {"/system/apex/com.android.extservices.capex",
                         "/system/apex/com.android.healthfitness.apex",
                         "/system/product/app/DeskClock/oat/arm64/DeskClock.odex"})

    def test_startup_rejects_substitutions_and_prior_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "mixed.zip"
            with zipfile.ZipFile(file, "x") as archive:
                for name in export["inventory"]():
                    archive.writestr(export["PREFIX"] + name, b"")
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                startup["verify"](file)
            with self.assertRaisesRegex(ValueError, "Wrong startup artifact"):
                startup["changes"](file, file, file)
            with self.assertRaisesRegex(ValueError, "unused output"):
                startup["build"](file, file, file, file, file)

    def test_only_system_and_its_bindings_change(self):
        prior = export["yuv"]["inventory"]()
        new = export["inventory"]()
        self.assertEqual(list(prior), list(new))
        self.assertEqual(len(new), 9)
        self.assertEqual({name for name in prior if prior[name] != new[name]},
                         {"trial/SHA256SUMS", "trial/images.sha256", "trial/initrd", "pair/system.img"})
        self.assertEqual(export["STAGE"], "j72t-android-stage-5d470d18-6164a6b7")
        self.assertEqual(prior["pair/system.img"][0], new["pair/system.img"][0])

    def test_rejects_malformed_or_substituted_archives(self):
        specs = export["inventory"]()
        first = next(iter(specs))
        self.assertLess(specs[first][0], 1024)
        with tempfile.TemporaryDirectory() as tmp:
            for fault in ("duplicate", "missing", "symlink", "size", "content", "old"):
                with self.subTest(fault=fault):
                    path = Path(tmp) / (fault + ".zip")
                    prefix = export["yuv"]["PREFIX"] if fault == "old" else export["PREFIX"]
                    with zipfile.ZipFile(path, "x") as out:
                        for name, (size, _) in specs.items():
                            if name == first and fault == "missing":
                                continue
                            info = zipfile.ZipInfo(prefix + name)
                            kind = stat.S_IFLNK if name == first and fault == "symlink" else stat.S_IFREG
                            info.external_attr = (kind | 0o400) << 16
                            out.writestr(info, bytes(size + (fault == "size")) if name == first else b"")
                        if fault == "duplicate":
                            with warnings.catch_warnings():
                                warnings.simplefilter("ignore", UserWarning)
                                out.writestr(prefix + first, b"")
                    expected = ("inventory" if fault in ("missing", "duplicate", "old")
                                else "type or size" if fault in ("size", "symlink")
                                else "archive member")
                    with self.assertRaisesRegex(ValueError, expected):
                        export["verify"](path)

    def test_existing_destination_is_never_replaced(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "candidate.zip"
            file.write_bytes(b"original")
            with self.assertRaisesRegex(ValueError, "unused output"):
                export["build"](file, file, file, file)
            self.assertEqual(file.read_bytes(), b"original")


if __name__ == "__main__":
    unittest.main()
