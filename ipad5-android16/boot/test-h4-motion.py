"""Reject mixed builds and untrusted inputs to the VM motion experiment."""
import io
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

here = Path(__file__).resolve().parent
motion = runpy.run_path(str(here / "h4-motion.py"))


class Motion(unittest.TestCase):
    def test_pins_follow_current_search_only(self):
        pins = motion["PINS"]
        self.assertEqual(set(pins), {".apk", ".odex", ".vdex"})
        for ext, (old, new) in pins.items():
            self.assertEqual(old, motion["press"]["CURRENT"][ext][1])
            self.assertNotEqual(old, new)
        self.assertNotEqual(motion["SOURCE_SYSTEM"], motion["OUTPUT_SYSTEM"])

    def test_home_input_must_be_the_complete_launch_only_build(self):
        self.assertEqual(set(motion["PINS"]), set(motion["HOME_PINS"]))
        for ext, (old, new) in motion["HOME_PINS"].items():
            self.assertEqual(old, motion["PINS"][ext][1])
            self.assertNotIn(new, motion["PINS"][ext])
        self.assertEqual(len({motion[k] for k in ("INPUT", "RESULT", "HOME_RESULT")}), 3)
        self.assertEqual(len({motion[k] for k in ("SOURCE_SYSTEM", "OUTPUT_SYSTEM", "HOME_SYSTEM")}), 3)
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError, "Unexpected Canvas launcher"):
                motion["motion_dex"](Path(tmp), Path(tmp)/"new", b"wrong", home=True)
            with self.assertRaisesRegex(ValueError, "Wrong launcher bundle"):
                motion["inventory"](Path(tmp), home=True)

    def test_dock_build_never_accepts_a_mixed_launcher(self):
        for ext, (old, new) in motion["DOCK_PINS"].items():
            self.assertEqual(old, motion["PINS"][ext][1])
            self.assertNotIn(new, motion["HOME_PINS"][ext])
        self.assertNotEqual(motion["DOCK_SYSTEM"], motion["HOME_SYSTEM"])
        self.assertNotEqual(motion["DOCK_RESULT"], motion["HOME_RESULT"])
        with self.assertRaisesRegex(ValueError, "Expected the Home return build"):
            motion["shorten_dock"](bytes.fromhex("38010500130058020f00390005001300e8030f0013002c010f00"))
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for ext in (".apk", ".odex", ".vdex"):
                (folder / ("Launcher3QuickStep"+ext)).write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "Unexpected launcher"):
                motion["inventory"](folder, dock=True)

    def test_bad_launcher_never_reaches_java(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "work"
            with self.assertRaisesRegex(ValueError, "Unexpected Canvas launcher"):
                motion["motion_dex"](Path(tmp), work, b"wrong")
            self.assertFalse(work.exists())

    def test_no_mixed_or_partial_bundle(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for ext in (".apk", ".vdex", ".odex"):
                (folder / ("Launcher3QuickStep" + ext)).write_bytes(b"old")
                with self.assertRaises(ValueError):
                    motion["inventory"](folder)

    def test_never_replace_existing_output_or_publish_bad_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "new.img"
            dest.write_bytes(b"keep")
            with self.assertRaisesRegex(ValueError, "unused"):
                motion["stage"](io.BytesIO(), Path(tmp), dest)
            self.assertEqual(dest.read_bytes(), b"keep")
            dest.unlink()
            with patch.dict(motion["stage"].__globals__, inventory=lambda _, **kw: {}):
                with self.assertRaisesRegex(ValueError, "Wrong input"):
                    motion["stage"](io.BytesIO(b"wrong"), Path(tmp), dest)
            self.assertEqual(list(Path(tmp).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
