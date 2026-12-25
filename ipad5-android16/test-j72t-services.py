"""Offline service inventory tests. These use synthetic metadata only."""
import hashlib
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

check = runpy.run_path(str(Path(__file__).with_name("check-j72t-services.py")))
keymint = "android.hardware.security.keymint"
gatekeeper = "android.hardware.gatekeeper"
manifest = '<manifest type="device"><hal format="aidl"><name>' + keymint + (
    '</name><fqname>IKeyMintDevice/default</fqname></hal></manifest>')
fragment = '<manifest type="device"><hal format="aidl"><name>' + gatekeeper + (
    '</name><interface><name>IGatekeeper</name><instance>default</instance>'
    '</interface></hal></manifest>')


class Inventory(unittest.TestCase):
    def test_reference_package_must_match_image_and_label(self):
        item = {"module": "example", "sha256": hashlib.sha256(b"checked").hexdigest(),
                "interfaces": [gatekeeper]}
        reference = {"targets": ["gatekeeper"], "audit": lambda out, name: item}
        files = {"cat /apex/example.apex": b"checked",
                 "ea_get -f /dev/stdout /apex/example.apex security.selinux":
                     b"u:object_r:vendor_apex_file:s0\0"}
        def verify():
            with patch("runpy.run_path", return_value=reference):
                return check["verified_packages"](lambda image, cmd: files[cmd],
                                                  Path("vendor.img"), Path("out"))
        self.assertEqual(verify(), [item])
        for command in files:
            with self.subTest(command=command), patch.dict(files, {command: b"changed"}):
                with self.assertRaises(ValueError):
                    verify()

    def test_library_is_not_service(self):
        paths = set(check["CLIENTS"]) | {"vendor/lib64/android.hardware.security.keymint-V1-ndk.so"}
        self.assertFalse(check["plan"](paths)["possible_providers"])
        paths.add("vendor/bin/hw/keymint-service")
        self.assertEqual(check["plan"](paths)["possible_providers"], ["vendor/bin/hw/keymint-service"])

    def test_wrong_instances(self):
        for source, before, after in (
            (manifest, "default", "strongbox"), (manifest, "device", "framework"),
            (fragment, "aidl", "hidl"), (fragment, "IGatekeeper", "Wrong"),
            (manifest, "IKeyMintDevice", "IKeyMintOperation"),
        ):
            self.assertEqual(check["declarations"](source.replace(before, after)), set())

    def test_legacy(self):
        legacy = manifest.replace("aidl", "hidl").replace(keymint, "android.hardware.keymaster")
        legacy = legacy.replace("IKeyMintDevice", "@4.1::IKeymasterDevice")
        self.assertEqual(check["declarations"](legacy), {"android.hardware.keymaster"})

    def test_inventory(self):
        def read(image, command, **kwargs):
            if command.startswith("stat /system/"):
                self.assertEqual(image.name, "system.img")
                return b"Type: regular Size: 2048"
            self.assertEqual(image.name, "vendor.img")
            return files[command]

        files = {"cat /etc/vintf/manifest.xml": manifest.encode(),
                 "ls -p /etc/vintf/manifest": b"/42/100644/0/0/cred.xml/132/\n",
                 "cat /etc/vintf/manifest/cred.xml": fragment.encode()}
        with patch("runpy.run_path", return_value={"read_fs": read}):
            report = check["images"](Path("fixture"))
            self.assertEqual(report["vendor_manifests_checked"], 2)
            self.assertFalse(report["missing_modern_declarations"])
            self.assertFalse(report["runtime_verified"])
            files["cat /etc/vintf/manifest.xml"] = b'<manifest type="device"/>'
            self.assertEqual(check["images"](Path("fixture"))["missing_modern_declarations"], [keymint])
            packages = [{"interfaces": [keymint], "runtime_verified": False}]
            with patch.dict(check["images"].__globals__, {"verified_packages": lambda *args: packages}):
                combined = check["images"](Path("fixture"), Path("out"))
                self.assertEqual(combined["missing_modern_declarations"], [])
                self.assertFalse(combined["runtime_verified"])


class VMPropertyTests(unittest.TestCase):
    def setUp(self):
        self.configure = runpy.run_path(str(Path(__file__).with_name("vm-keymint-properties.py")))["configure"]
        self.config = dict(BuildId="fixture", Platform_sdk_version=36, Platform_security_patch="2025-06-05")
        def profile(partition):
            fields = {"id": "fixture", "type": "userdebug", "version.sdk": 36, "tags": "test-keys"}
            return "".join(f"ro.{partition}.build.{key}={value}\n" for key, value in fields.items())
        self.system = profile("system") + "ro.build.version.security_patch=2025-06-05\n"
        self.vendor = profile("vendor") + "ro.vendor.build.security_patch=\nro.hardware.vulkan=pastel\n"

    def test_software_guest_properties(self):
        result = self.configure(self.config, self.system, self.vendor)
        for key in ("ro.vendor.build.security_patch", "ro.vendor.boot_security_patch"):
            self.assertEqual(result.splitlines().count(key + "=2025-06-05"), 1)
        with self.assertRaises(ValueError):
            self.configure(self.config, self.system, result)

    def test_refuse_board_mismatch_and_existing_metadata(self):
        for vendor in (self.vendor.replace("pastel", "j72s"), self.vendor.replace("fixture", "other"),
                       self.vendor.replace("userdebug", "user"), self.vendor + "ro.vendor.boot_security_patch=\n",
                       self.vendor + "ro.vendor.build.security_patch=\n",
                       self.vendor.replace("patch=\n", "patch=2025-05-01\n")):
            with self.subTest(vendor=vendor), self.assertRaises(ValueError):
                self.configure(self.config, self.system, vendor)

    def test_reject_invalid_or_mismatched_patch(self):
        for patch in ("", "2025-02-30", "2025-06-01"):
            with self.subTest(patch=patch), self.assertRaises(ValueError):
                self.configure(dict(self.config, Platform_security_patch=patch), self.system, self.vendor)


if __name__ == "__main__":
    unittest.main()
