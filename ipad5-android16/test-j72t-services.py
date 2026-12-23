"""Offline service inventory tests. These use synthetic metadata only."""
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


if __name__ == "__main__":
    unittest.main()
