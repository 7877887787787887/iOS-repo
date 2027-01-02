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
    def test_allocator_and_mapper_graphics_imports_are_checked(self):
        function = audit["graphics_imports"]
        required = ("mapper.minigbm.so", "gralloc.default.so", "libminigbm_gralloc.so",
                    "libminigbm_gralloc4_utils.so", "libdrm.so")
        for directory in ("vendor/lib64", "system/system/lib64"):
            folder = self.root / directory
            folder.mkdir(parents=True)
            (folder / "stub.so").touch()
        seen = set()

        def report(*args):
            name = Path(args[-1]).name
            if name == "stub.so":
                return "1: 1000 8 FUNC GLOBAL DEFAULT 1 required_symbol\n"
            seen.add(name)
            return ("(NEEDED) [stub.so]\n"
                    "1: 0000 0 FUNC GLOBAL DEFAULT UND required_symbol\n"
                    "2: 1000 248 OBJECT GLOBAL DEFAULT 1 HMI\n")

        with patch.dict(function.__globals__, cmd=report), redirect_stdout(io.StringIO()):
            function(self.root)
        self.assertTrue(set(required) <= seen)

        def broken(*args):
            text = report(*args)
            if Path(args[-1]).name == "mapper.minigbm.so":
                text = text.replace("UND required_symbol", "UND missing_mapper_symbol")
            return text

        with patch.dict(function.__globals__, cmd=broken), redirect_stdout(io.StringIO()):
            with self.assertRaisesRegex(ValueError, "mapper.minigbm.so unresolved"):
                function(self.root)

    def test_yuv_requires_source_and_allocator(self):
        for source, allocator in ((Path("source"), None), (None, Path("allocator"))):
            with self.assertRaisesRegex(ValueError, "requires both"):
                audit["audit"](Path("candidate"), Path("prebuilts"),
                               yuv_source=source, yuv_allocator=allocator)

    def test_yuv_rejects_package_before_image_extraction(self):
        verify = unittest.mock.Mock(side_effect=ValueError("rejected YUV package"))
        function = audit["audit"]
        with patch.object(function.__globals__["runpy"], "run_path",
                          return_value={"config": {"verify": verify}}):
            with self.assertRaisesRegex(ValueError, "rejected YUV package"):
                function(Path("candidate"), Path("prebuilts"),
                         yuv_source=Path("source"), yuv_allocator=Path("allocator"))
        verify.assert_called_once_with(Path("source"), Path("allocator"), Path("candidate"))

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_software_composer_profile(self):
        verify = audit["check_graphics_properties"]
        system = self.root / "system/system/build.prop"
        vendor = self.root / "vendor/build.prop"
        system.parent.mkdir(parents=True)
        vendor.parent.mkdir()
        gl = ("debug.renderengine.backend=skiaglthreaded\ndebug.hwui.renderer=skiagl\n"
              "service.sf.prime_shader_cache=0\n")
        driver = "ro.hardware.egl=angle\nro.hardware.vulkan=pastel\n"
        system.write_text(gl)
        vendor.write_text(driver)
        with redirect_stdout(io.StringIO()):
            verify(self.root)
        for prop, value in ((system, gl.replace("skiaglthreaded", "skiavkthreaded")),
                            (system, gl.replace("debug.hwui.renderer", "#debug.hwui.renderer")),
                            (system, gl + " service.sf.prime_shader_cache = 1\n"),
                            (vendor, driver.replace("pastel", "j72s")),
                            (vendor, driver.replace("angle", "other")),
                            (system.parent / "product/etc/build.prop",
                             " debug.renderengine.backend = skiavkthreaded\n")):
            prop.parent.mkdir(parents=True, exist_ok=True)
            prop.write_text(value)
            with self.assertRaisesRegex(ValueError, "H4 property"):
                verify(self.root)
            system.write_text(gl)
            vendor.write_text(driver)

    def test_dual_boot_args_reject_cpu_and_timer_changes(self):
        check = audit["check_dual_boot_arguments"]
        good = b"rdinit=/j72t-preinit nr_cpus=2 j72t_return=420-dual console=null\n"
        with redirect_stdout(io.StringIO()):
            check(good)
        for bad in (
            good.replace(b"nr_cpus=2", b"nr_cpus=1"),
            good.replace(b"j72t_return=420-dual", b"j72t_return=420"),
            good + b" nr_cpus=1",
            good + b" maxcpus=1",
            good + b" j72t_return=0",
            b"\xff",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check(bad)

    def test_graphics_import_versions(self):
        parse, provides = audit["graphics_symbols"], audit["provides"]
        imports, exports = parse("""
  1: 0000 0 FUNC GLOBAL DEFAULT UND sync_wait@LIBSYNC (3)
  2: 0000 0 FUNC WEAK DEFAULT UND optional
  3: 1000 92 <OS specific>: 10 GLOBAL DEFAULT 15 memcpy@@LIBC
  4: 2000 8 FUNC GLOBAL DEFAULT 14 sync_wait
  5: 3000 8 FUNC GLOBAL HIDDEN 14 hidden
  000000: Version: 1  File: libsync.so  Cnt: 1
  0x0050: Name: LIBSYNC  Flags: none  Version: 3
""")
        self.assertEqual(imports, {("libsync.so", "sync_wait@LIBSYNC")})
        self.assertNotIn("hidden", exports)
        libs = {"libsync.so": (exports, {"LIBC"})}
        self.assertTrue(provides(libs, "libsync.so", "sync_wait@LIBSYNC"))
        self.assertTrue(provides(libs, None, "memcpy"))
        self.assertTrue(provides(libs, "libsync.so", "memcpy@LIBC"))
        self.assertFalse(provides(libs, "libsync.so", "memcpy@OTHER"))
        self.assertFalse(provides(libs, "other.so", "sync_wait@LIBSYNC"))
        self.assertFalse(provides(libs, "libsync.so", "sync_wait@LIBC"))
        with self.assertRaisesRegex(ValueError, "version provider"):
            parse("1: 0000 0 FUNC GLOBAL DEFAULT UND sync_wait@LIBSYNC (3)")

    def test_unknown_firmware_layout(self):
        with self.assertRaisesRegex(ValueError, "kernel firmware layout"):
            audit["check_firmware_pair"](b"other kernel", self.root)

    def test_wifi_binding(self):
        check = audit["check_wifi_config"]
        xml = self.root / "etc/wifi/vendor_hals/j72s.xml"
        lib = self.root / "lib64/libwifi-hal-j72s.so"
        init = self.root / "etc/init"
        for directory in (xml.parent, lib.parent, init):
            directory.mkdir(parents=True)
        lib.touch()
        xml.write_text('<WifiVendorHal version="1"><primary>1</primary>'
                       '<path>/vendor/lib64/libwifi-hal-j72s.so</path></WifiVendorHal>')
        for rc, service, binary, api in (
            ("android.hardware.wifi-service", "vendor.wifi_hal_legacy", "android.hardware.wifi-service", "wifi.IWifi"),
            ("android.hardware.wifi.supplicant-service", "wpa_supplicant", "wpa_supplicant", "wifi.supplicant.ISupplicant"),
            ("hostapd.android", "hostapd", "hostapd", "wifi.hostapd.IHostapd"),
        ):
            file = init / (rc + ".rc")
            file.write_text(f"service {service} /vendor/bin/hw/{binary}\n"
                            f"    interface aidl android.hardware.{api}/default\n")
        symbol = "FUNC GLOBAL DEFAULT 12 init_wifi_vendor_hal_func_table"
        with patch.dict(check.__globals__, cmd=lambda *args: symbol):
            check(self.root)
            for path, old, new, error in (
                (xml, "j72s", "other", "primary"),
                (file, "    interface", "service other /bin/other\n    interface", "interface"),
                (file, "/hw/hostapd", "/hw/other", "service"),
            ):
                saved = path.read_text()
                path.write_text(saved.replace(old, new))
                with self.assertRaisesRegex(ValueError, error):
                    check(self.root)
                path.write_text(saved)
            symbol = symbol.replace("12", "UND")
            with self.assertRaisesRegex(ValueError, "factory export"):
                check(self.root)

    def test_tablet_file_delta_rejects_retargeted_links_and_unexpected_files(self):
        import stat
        delta = runpy.run_path(str(Path(__file__).with_name("check-h4-tablet-delta.py")))
        files = delta["expected_files"]()
        before = {path: (stat.S_IFREG, "old") for path in files}
        after = {path: (stat.S_IFREG, pin) for path, pin in files.items()}
        before["link"] = after["link"] = (stat.S_IFLNK, "init")
        self.assertEqual(delta["compare"](before, after), sorted(files))
        first = next(iter(files))
        for bad in (dict(after, link=(stat.S_IFLNK, "other")), dict(after, extra=(stat.S_IFDIR, None)),
                    {**after, first: (stat.S_IFLNK, files[first])}, {**after, first: before[first]},
                    {path: row for path, row in after.items() if path != first}):
            with self.assertRaises(ValueError):
                delta["compare"](before, bad)

    def test_codec_package_does_not_share_the_previous_stage(self):
        spec = runpy.run_path(str(Path(__file__).with_name("h4-tablet-codec.py")))
        old = spec["tablet"]
        pair = spec["PAIR"]
        self.assertEqual(pair["system.img"], old["PAIR"]["system.img"])
        self.assertNotEqual(pair["vendor.img"], old["PAIR"]["vendor.img"])
        name = spec["stage_name"](pair)
        self.assertEqual(name, "j72t-android-stage-7158b701-2e13bba1")
        self.assertNotEqual(name, spec["c"]["stage_name"](old["PAIR"]))
        data = (name.encode() + b"\n") * 4
        root = spec["image_root"]
        with patch.dict(root.__globals__, SCRIPT=hashlib.sha256(data).hexdigest()):
            self.assertEqual(root(data, pair), Path("/") / name)
            for changed, target in ((data, old["PAIR"]), (data + b" ", pair),
                                    (data, {**pair, "vendor.img": "2e13bba1" + "0" * 56})):
                with self.assertRaises(ValueError):
                    root(changed, target)
        for check in (old["image_root"], spec["c"]["image_root"]):
            with self.assertRaises(ValueError):
                check(data, pair)

    def test_codec_package_preserves_earlier_outputs(self):
        spec = runpy.run_path(str(Path(__file__).with_name("h4-tablet-codec.py")))
        with self.assertRaisesRegex(ValueError, "new private output"):
            spec["build"](None, self.root)
        (self.root / "trial").mkdir()
        (self.root / "pair").mkdir()
        (self.root / "trial/SHA256SUMS").write_text("mismatched source")
        with self.assertRaisesRegex(ValueError, "tablet308 manifest"):
            spec["build"](self.root, self.root / "output")
        self.assertFalse((self.root / "output").exists())

    def test_tablet_preinit_is_separate_from_live_and_original_profiles(self):
        tablet = runpy.run_path(str(Path(__file__).with_name("h4-tablet-package.py")))
        original = tablet["dual"]["LAUNCH"]
        pair = tablet["PAIR"]
        self.assertNotEqual(pair["system.img"], original["system.img"])
        self.assertEqual(pair["vendor.img"], original["vendor.img"])
        name = tablet["c"]["stage_name"](pair)
        data = (name.encode() + b"\n") * 4
        check = tablet["image_root"]
        with patch.dict(check.__globals__, SCRIPT=hashlib.sha256(data).hexdigest()):
            self.assertEqual(check(data, pair), Path("/") / name)
            for script, pins in ((data + b" ", pair), (data, original),
                                 (data, {**pair, "vendor.img": "0" * 64})):
                with self.assertRaises(ValueError):
                    check(script, pins)
        with self.assertRaises(ValueError):
            tablet["c"]["image_root"](data, pair)

    def test_tablet_output_must_be_new_and_source_must_match(self):
        tablet = runpy.run_path(str(Path(__file__).with_name("h4-tablet-package.py")))
        with self.assertRaisesRegex(ValueError, "new private output"):
            tablet["build"](None, None, None, None, self.root)
        (self.root / "trial").mkdir()
        (self.root / "pair").mkdir()
        (self.root / "trial/SHA256SUMS").write_text("not the source package")
        with self.assertRaisesRegex(ValueError, "launch104"):
            tablet["payload"](self.root)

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

    def test_runtime_target_report_checks_the_exact_link(self):
        for name in ("system", "vendor", "apex"):
            (self.root / name).mkdir()
        cache = self.root / "system/cache"
        cache.symlink_to("/data/cache")
        with redirect_stdout(io.StringIO()) as logged:
            self.assertEqual(audit["links"](self.root), {"/cache": ("/data/cache", "/data")})
            self.assertIn("first missing path /data", logged.getvalue())
            (self.root / "system/data/cache").mkdir(parents=True)
            self.assertEqual(audit["links"](self.root), {})
        cache.unlink()
        cache.symlink_to("/data/elsewhere")
        with self.assertRaisesRegex(ValueError, "Unresolved link"):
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
