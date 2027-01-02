"""Offline checks for the J72t diagnostic export."""
from io import BytesIO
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
retry = runpy.run_path(str(Path(__file__).with_name("export-h4-revalidate.py")))
bands = runpy.run_path(str(Path(__file__).with_name("export-h4-bands.py")))
shade = runpy.run_path(str(Path(__file__).with_name("export-h4-shade.py")))
lift = runpy.run_path(str(Path(__file__).with_name("export-h4-lift.py")))


class SearchPackage(unittest.TestCase):
    def test_scroll_tiles_only_changes_driver_and_bindings(self):
        export = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))["diagnostic_export"]
        device = export(False, scroll_tiles=True)
        vm = device["vm"]
        self.assertEqual(device["COMPOSER"], vm["DRIVERS"][vm["SCROLL_TILES"]])
        self.assertNotEqual(device["VENDOR"], vm["SCROLL_TILES"].vendor)
        self.assertNotEqual(device["VENDOR"], vm["PROBE_TILES"].vendor)
        self.assertNotEqual(device["SYSTEM"], vm["PROBE_TILES"].target_system)
        self.assertNotEqual(device["INITRD"], vm["POINTER_WORK"].ramdisk)
        self.assertEqual(device["STAGE"], "j72t-android-stage-49fc0969-14817490")
        prior = export(False, bar_blend=True)
        self.assertEqual(device["OVERLAYS"], prior["OVERLAYS"])
        before, after = prior["inventory"](), device["inventory"]()
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual({k for k in before if before[k] != after[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        for other in ("bar_blend", "restore", "opaque", "flat_fade", "startup", "panel"):
            with self.assertRaisesRegex(ValueError, "Cannot mix scroll tile"):
                export(scroll_tiles=True, **{"startup": False, other: True})

    def test_bar_blend_only_changes_driver_and_bindings(self):
        export = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))["diagnostic_export"]
        device = export(False, bar_blend=True)
        vm = device["vm"]
        self.assertEqual(device["COMPOSER"], vm["DRIVERS"][vm["BAR_BLEND"]])
        self.assertNotEqual(device["VENDOR"], vm["BAR_BLEND"].vendor)
        self.assertEqual(device["STAGE"], "j72t-android-stage-49fc0969-a895c436")
        prior = export(False, opaque=True)
        self.assertEqual(device["OVERLAYS"], prior["OVERLAYS"])
        before, after = prior["inventory"](), device["inventory"]()
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual({k for k in before if before[k] != after[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        for other in ("restore", "opaque", "flat_fade", "startup", "panel"):
            with self.assertRaisesRegex(ValueError, "Cannot mix bar blend"):
                export(bar_blend=True, **{"startup": False, other: True})

    def test_restore_only_changes_driver_and_bindings(self):
        export = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))["diagnostic_export"]
        device = export(False, restore=True)
        vm = device["vm"]
        self.assertEqual(device["COMPOSER"], vm["DRIVERS"][vm["RESTORE"]])
        self.assertNotEqual(device["VENDOR"], vm["RESTORE"].vendor)
        self.assertEqual(device["STAGE"], "j72t-android-stage-49fc0969-94df3315")
        prior = export(False, opaque=True)
        self.assertEqual(device["OVERLAYS"], prior["OVERLAYS"])
        before, after = prior["inventory"](), device["inventory"]()
        self.assertEqual(before.keys(), after.keys())
        self.assertEqual({k for k in before if before[k] != after[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        for other in ("opaque", "flat_fade", "startup", "panel"):
            with self.assertRaisesRegex(ValueError, "Cannot mix restore"):
                export(restore=True, **{"startup": False, other: True})

    def test_flat_fade_composer_preserves_workspace_system(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))
        bars = audit["diagnostic_export"](False, flat_fade=True)
        self.assertEqual(bars["SYSTEM"], bars["vm"]["PLAIN"].target_system)
        self.assertEqual(bars["COMPOSER"], bars["vm"]["DRIVERS"][bars["vm"]["FLAT_FADE"]])
        self.assertNotEqual(bars["VENDOR"], bars["vm"]["FLAT_FADE"].vendor)
        self.assertEqual(bars["STAGE"], "j72t-android-stage-49fc0969-4a1a9588")
        old, new = bars["prior"]["inventory"](), bars["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        with self.assertRaisesRegex(ValueError, "Cannot mix flat fade"):
            audit["diagnostic_export"](False, flat_fade=True, opaque=True)

    def test_opaque_composer_preserves_workspace_system(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))
        bars = audit["diagnostic_export"](False, opaque=True)
        self.assertEqual(bars["SYSTEM"], bars["vm"]["PLAIN"].target_system)
        self.assertEqual(bars["COMPOSER"], bars["vm"]["DRIVERS"][bars["vm"]["OPAQUE"]])
        self.assertNotEqual(bars["VENDOR"], bars["vm"]["OPAQUE"].vendor)
        self.assertEqual(bars["STAGE"], "j72t-android-stage-49fc0969-555e3c7f")
        old, new = bars["prior"]["inventory"](), bars["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        with self.assertRaisesRegex(ValueError, "Cannot mix opaque"):
            audit["diagnostic_export"](False, opaque=True, workspace=True)

    def test_workspace_keeps_device_vendor_and_rejects_instrumented_launcher(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))
        wall = audit["diagnostic_export"](False, workspace=True)
        rows = wall["prior"]
        self.assertEqual(wall["SYSTEM"], rows["vm"]["PLAIN"].target_system)
        self.assertNotEqual(wall["SYSTEM"], rows["vm"]["WALL"].target_system)
        self.assertEqual(wall["STAGE"], "j72t-android-stage-49fc0969-b239f383")
        for name in ("COMPOSER", "OVERLAYS", "VENDOR"):
            self.assertEqual(wall[name], rows[name])
        old, new = rows["inventory"](), wall["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/system.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        self.assertEqual(set(wall["wall"]["PLAIN_PINS"]), {".apk", ".odex", ".vdex"})
        for ext, (source, target) in wall["wall"]["PLAIN_PINS"].items():
            self.assertEqual(source, wall["wall"]["feedback"]["PINS"][ext][1])
            self.assertNotEqual(target, wall["wall"]["PINS"][ext][1])
        for key in ("startup", "preopt", "panel", "revalidate", "bands", "shade", "lift", "fade", "rows"):
            with self.assertRaisesRegex(ValueError, "Cannot mix workspace"):
                audit["diagnostic_export"](**{"startup": False, "workspace": True, key: True})

    def test_rows_change_only_device_composer_and_bindings(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))
        rows = audit["diagnostic_export"](False, rows=True)
        fade = rows["prior"]
        self.assertEqual(rows["COMPOSER"], rows["vm"]["DRIVERS"][rows["vm"]["ROWS"]])
        self.assertNotEqual(rows["COMPOSER"], fade["COMPOSER"])
        self.assertEqual(rows["OVERLAYS"], fade["OVERLAYS"])
        self.assertEqual(rows["STAGE"], "j72t-android-stage-d191ed72-b239f383")
        self.assertNotEqual(rows["VENDOR"], rows["vm"]["ROWS"].vendor)
        old, new = fade["inventory"](), rows["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        for key in ("startup", "preopt", "panel", "revalidate", "bands", "shade", "lift", "fade"):
            with self.assertRaisesRegex(ValueError, "Cannot mix row"):
                audit["diagnostic_export"](**{"startup": False, "rows": True, key: True})
        with tempfile.TemporaryDirectory() as tmp:
            hwc = Path(tmp) / "composer"
            hwc.write_bytes(bytes(319256))
            out = Path(tmp) / "bad.zip"
            with self.assertRaises(ValueError):
                rows["build"](None, hwc, out)
            self.assertFalse(out.exists())

    def test_fade_cannot_mix_with_other_profiles(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))
        fade = audit["diagnostic_export"](False, fade=True)
        self.assertEqual(fade["COMPOSER"], lift["COMPOSER"])
        for key in ("startup", "preopt", "panel", "revalidate", "bands", "shade", "lift"):
            with self.assertRaisesRegex(ValueError, "Cannot mix splash"):
                audit["diagnostic_export"](**{"startup": False, "fade": True, key: True})

    def test_fade_keeps_device_graphics_and_binds_only_splash_changes(self):
        fade = runpy.run_path(str(Path(__file__).with_name("export-h4-fade.py")))
        old, new = lift["inventory"](), fade["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        self.assertEqual(fade["STAGE"], "j72t-android-stage-d191ed72-938aff52")
        self.assertNotEqual(fade["VENDOR"], lift["vm"]["FADE_ONLY"].vendor)
        self.assertEqual(fade["OVERLAYS"].keys(), lift["OVERLAYS"].keys())
        self.assertEqual({k for k in lift["OVERLAYS"] if lift["OVERLAYS"][k] != fade["OVERLAYS"][k]},
                         {"J72tVmLaunch.apk"})
        with tempfile.TemporaryDirectory() as tmp:
            apk = Path(tmp) / "J72tVmLaunch.apk"
            apk.write_bytes(bytes(8339))
            output = Path(tmp) / "invalid.zip"
            with self.assertRaises(ValueError):
                fade["build"](None, apk, output)
            self.assertFalse(output.exists())

    def test_lift_cannot_mix_with_another_display_profile(self):
        audit = runpy.run_path(str(Path(__file__).with_name("audit-h4-package.py")))
        selected = audit["diagnostic_export"](False, lift=True)
        self.assertEqual(selected["COMPOSER"], lift["vm"]["DRIVERS"][lift["vm"]["LIFT"]])
        for key in ("startup", "preopt", "panel", "revalidate", "bands", "shade"):
            with self.assertRaisesRegex(ValueError, "Cannot mix lift"):
                audit["diagnostic_export"](**{"startup": False, "lift": True, key: True})

    def test_lift_preserves_kernel_system_and_recovery(self):
        old, new = shade["inventory"](), lift["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        self.assertEqual(lift["STAGE"], "j72t-android-stage-d191ed72-e1a6fa3a")
        self.assertEqual(new["trial/initrd"], (14934861, lift["INITRD"]))
        self.assertEqual(new["trial/SHA256SUMS"], (470, lift["LIST"]))
        self.assertEqual(new["pair/vendor.img"], (134217728, lift["VENDOR"]))
        self.assertNotEqual(lift["VENDOR"], lift["vm"]["LIFT"].vendor)
        self.assertNotEqual(lift["COMPOSER"], shade["COMPOSER"])
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "wrong.zip"
            with zipfile.ZipFile(candidate, "x") as z:
                for name in old:
                    z.writestr(shade["PREFIX"] + name, b"")
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                lift["verify"](candidate)

    def test_shade_preserves_kernel_system_and_recovery(self):
        old, new = bands["inventory"](), shade["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        self.assertEqual(shade["STAGE"], "j72t-android-stage-d191ed72-6ab927ca")
        self.assertEqual(new["trial/initrd"], (14934847, shade["INITRD"]))
        self.assertEqual(new["trial/SHA256SUMS"], (470, shade["LIST"]))
        self.assertEqual(new["pair/vendor.img"], (134217728, shade["VENDOR"]))
        self.assertNotEqual(shade["VENDOR"], shade["vm"]["SHADE"].vendor)
        self.assertNotEqual(shade["COMPOSER"], bands["COMPOSER"])
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "wrong.zip"
            with zipfile.ZipFile(candidate, "x") as z:
                for name in old:
                    z.writestr(bands["PREFIX"] + name, b"")
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                shade["verify"](candidate)

    def test_bands_binds_device_images_to_the_original_boot_files(self):
        old, new = retry["inventory"](), bands["inventory"]()
        self.assertEqual(list(old), list(new))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/system.img", "pair/vendor.img", "trial/initrd",
                          "trial/SHA256SUMS", "trial/images.sha256"})
        self.assertEqual(bands["STAGE"], "j72t-android-stage-d191ed72-f9d9ca1a")
        self.assertEqual(new["pair/system.img"], (old["pair/system.img"][0], bands["SYSTEM"]))
        self.assertEqual(new["pair/vendor.img"], (134217728, bands["VENDOR"]))
        self.assertEqual(new["trial/initrd"], (14934867, bands["INITRD"]))
        self.assertEqual(new["trial/SHA256SUMS"], (470, bands["LIST"]))
        self.assertNotEqual(bands["VENDOR"], bands["vm"]["BANDS"].vendor)
        self.assertNotEqual(bands["COMPOSER"], retry["COMPOSER"])

    def test_bands_rejects_other_profiles_and_wrong_vendor_before_modification(self):
        with tempfile.TemporaryDirectory() as tmp:
            candidate = Path(tmp) / "wrong.zip"
            with zipfile.ZipFile(candidate, "x") as z:
                for name in retry["inventory"]():
                    z.writestr(retry["PREFIX"] + name, b"")
            original = candidate.read_bytes()
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                bands["verify"](candidate)
            with self.assertRaisesRegex(ValueError, "Expected private VM vendor"):
                bands["remove_vm_log_hook"](candidate)
            self.assertEqual(candidate.read_bytes(), original)

    def test_revalidation_changes_vendor_and_its_bindings_only(self):
        old, new = panel["inventory"](), retry["inventory"]()
        self.assertEqual(list(new), list(old))
        self.assertEqual({k for k in old if old[k] != new[k]},
                         {"pair/vendor.img", "trial/initrd", "trial/images.sha256", "trial/SHA256SUMS"})
        self.assertEqual(retry["STAGE"], "j72t-android-stage-38fa239f-9f69a6a3")
        self.assertEqual(new["trial/SHA256SUMS"], (470, retry["LIST"]))
        self.assertEqual(new["pair/vendor.img"], (134217728, retry["VENDOR"]))
        self.assertEqual(new["trial/initrd"], (14934849, retry["INITRD"]))
        vm = runpy.run_path(str(Path(__file__).with_name("h4-vm-pacing.py")))
        hwc, vendor, ram = vm["TASKBAR"]["revalidate"]
        self.assertEqual(retry["COMPOSER"], hwc)
        self.assertNotEqual(retry["COMPOSER"], panel["COMPOSER"])
        self.assertNotEqual(retry["VENDOR"], vendor)
        self.assertNotEqual(retry["INITRD"], ram)
        self.assertNotEqual(retry["SYSTEM"], vm["DOCK_SYSTEM"])

    def test_revalidation_checks_all_other_vendor_bytes(self):
        original = bytes(4096*3)
        def check(data, blocks=(1,)):
            return retry["other_blocks"](BytesIO(data), len(original), set(blocks))
        digest = check(original)
        for pos in (1399, 1400, 1407, 1408, 4095, 4096, 8191, 8192, len(original)-1):
            other = bytearray(original)
            other[pos] ^= 1
            self.assertEqual(check(other) == digest, 1400 <= pos < 1408 or 4096 <= pos < 8192, pos)
        for blocks in ((), (0,), (3,), (-1, 1)):
            with self.assertRaises(ValueError):
                check(original, blocks)
        for malformed in (original[:-1], original+b"x"):
            with self.assertRaises(ValueError):
                check(malformed)

    def test_revalidation_rejects_old_archive_and_unknown_composer(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            wrong = root / "old.zip"
            with zipfile.ZipFile(wrong, "x") as archive:
                for name in panel["inventory"]():
                    archive.writestr(panel["PREFIX"] + name, b"")
            with self.assertRaisesRegex(ValueError, "archive inventory"):
                retry["verify"](wrong)
            hwc = root / "composer"
            hwc.write_bytes(bytes(319240))
            with self.assertRaisesRegex(ValueError, "Unexpected content"):
                retry["build"](wrong, hwc, root / "out.zip")
            self.assertFalse((root / "out.zip").exists())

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
