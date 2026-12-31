"""Geometry and archive invariants for the VM-only J72t panel."""
import gzip
import hashlib
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch

here = Path(__file__).parent
edid = runpy.run_path(str(here / "vkms-panel.py"))["edid"]
replace = runpy.run_path(str(here / "derive-h4-panel.py"))["replace_driver"]


def entry(name, content):
    raw = b"070701" + b"".join(f"{n:08x}".encode() for n in
        (1, 0o100600, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name)+1, 0))
    raw += name + b"\0"
    raw += bytes(-len(raw) % 4) + content
    return raw + bytes(-len(raw) % 4)


class PanelTest(unittest.TestCase):
    def test_descriptor(self):
        data = edid()
        self.assertEqual(len(data), 128)
        self.assertEqual(sum(data) % 256, 0)
        self.assertEqual(data[:8], b"\0" + b"\xff"*6 + b"\0")
        def pair(pos):
            return (data[pos] + (data[pos+2] >> 4)*256, data[pos+1] + (data[pos+2] & 15)*256)
        w, hb = pair(56)
        h, vb = pair(59)
        self.assertEqual((w, h, *pair(66)), (1536, 2048, 148, 197))
        self.assertEqual(int.from_bytes(data[54:56], "little")*10000, (w+hb)*(h+vb)*60)

    def test_sync_overlay(self):
        first = gzip.compress(b"original")
        panel = entry(b"vkms.ko", b"unchanged")
        tail = entry(b"TRAILER!!!", b"")
        old = entry(b"j72t-vm-pcm.ko", b"old")
        sha = lambda v: hashlib.sha256(v).hexdigest()
        with patch.dict(replace.__globals__["audio"], TIMING_MODULE=sha(b"old"), SYNC_MODULE=sha(b"sync")):
            base = first + gzip.compress(panel + old + tail)
            out = replace(base, b"sync", sync=True)
            expected = panel + entry(b"j72t-vm-pcm.ko", b"sync") + tail
            self.assertTrue(gzip.decompress(out[len(first):]).startswith(expected))
            for invalid in (panel, panel + old*2, panel + entry(b"j72t-vm-pcm.ko", b"other")):
                with self.assertRaises(ValueError):
                    replace(first + gzip.compress(invalid + tail), b"sync", sync=True)
            with self.assertRaises(ValueError):
                replace(base, b"wrong", sync=True)

    def test_overlay(self):
        first = gzip.compress(b"original")
        other = entry(b"init", b"unchanged")
        tail = entry(b"TRAILER!!!", b"")
        old = entry(b"vkms.ko", b"old")
        sha = lambda v: hashlib.sha256(v).hexdigest()
        with patch.dict(replace.__globals__, ORIGINAL=sha(b"old"), PANEL=sha(b"module")):
            base = first + gzip.compress(other + old + tail)
            import os
            with patch.dict(os.environ, J72T_VM_PANEL_TIMING="1"), patch.dict(
                    replace.__globals__, TIMED_PANEL=sha(b"timing")):
                with self.assertRaises(ValueError):
                    replace(base, b"module")
                self.assertTrue(replace(base, b"timing").startswith(first))
            with self.assertRaises(ValueError):
                replace(base, b"timing")
            with patch.dict(os.environ, J72T_VM_PREFETCH="1"), patch.dict(
                    replace.__globals__, PREFETCH=sha(b"prefetch")):
                with self.assertRaises(ValueError):
                    replace(base, b"prefetch")
                with patch.dict(os.environ, J72T_VM_PANEL_TIMING="1"):
                    self.assertTrue(replace(base, b"prefetch").startswith(first))
                    with self.assertRaises(ValueError):
                        replace(base, b"module")
            out = replace(base, b"module")
            self.assertTrue(out.startswith(first))
            self.assertTrue(gzip.decompress(out[len(first):]).startswith(other + entry(b"vkms.ko", b"module") + tail))
            for bad in (first, first + gzip.compress(tail), first + gzip.compress(old*2 + tail),
                        first + gzip.compress(entry(b"vkms.ko", b"bad") + tail)):
                with self.assertRaises(ValueError):
                    replace(bad, b"module")
            with self.assertRaises(ValueError):
                replace(base, b"wrong")


if __name__ == "__main__":
    unittest.main()
