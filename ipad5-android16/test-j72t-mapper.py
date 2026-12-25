"""Check the native mapper format emitted by AOSP assemble_vintf."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

check = runpy.run_path(str(Path(__file__).with_name("check-j72t-ui.py")))["hal_errors"]


class MapperTest(unittest.TestCase):
    context = b"mapper/minigbm u:object_r:hal_graphics_mapper_service:s0\n"

    def evaluate(self, body, kind="native", name="mapper", contexts=context):
        xml = (f'<manifest type="device"><hal format="{kind}"><name>{name}</name>'
               f'{body}</hal></manifest>').encode()
        expected = check.__globals__["HAL_MANIFESTS"]["mapper.minigbm.xml"]

        def read(image, command, *, allow_missing=False):
            if command == "stat /etc/selinux/vendor_service_contexts":
                self.assertTrue(allow_missing)
                if contexts is None:
                    return b""
                return f"Type: regular  Size: {len(contexts)}".encode()
            if command.endswith("vendor_service_contexts"):
                self.assertTrue(contexts)
                return contexts
            if command.startswith("ea_get"):
                return b"u:object_r:vendor_idc_file:s0"
            if command.endswith("build.prop"):
                return b"debug.renderengine.backend=skiavkthreaded"
            return xml

        with patch.dict(check.__globals__, HAL_LABELS={}, read_fs=read,
                        HAL_MANIFESTS={"mapper.minigbm.xml": expected}):
            return check("system", "vendor")

    def test_native(self):
        self.assertEqual(self.evaluate("<fqname>@5.0/minigbm</fqname>"), [])

    def test_mapper_lookup(self):
        for contexts in (None, b"", b"# " + self.context, self.context * 2,
                         self.context.replace(b"mapper_service", b"allocator_service")):
            with self.subTest(contexts=contexts):
                self.assertIn("Missing, duplicate or incorrect mapper/minigbm service context",
                              self.evaluate("<fqname>@5.0/minigbm</fqname>", contexts=contexts))

    def test_reject(self):
        good = "<fqname>@5.0/minigbm</fqname>"
        for body in [good.replace("5.0", "4.0"), good.replace("minigbm", "other"),
                     good * 2, "<version>4.0</version>" + good, ""]:
            with self.subTest(body=body):
                self.assertIn("Unexpected HAL service in mapper.minigbm.xml", self.evaluate(body))
        self.assertTrue(self.evaluate(good, kind="aidl"))
        self.assertTrue(self.evaluate(good, name="other"))


if __name__ == "__main__":
    unittest.main()
