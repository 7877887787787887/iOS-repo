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
    def test_refusal_overlay_pins_guest_and_stage(self):
        derive = runpy.run_path(str(here / "derive-h4-panel.py"))
        inject = derive["rejection_guest"]
        first = gzip.compress(b"core")
        end = entry(b"TRAILER!!!", b"")
        old = entry(b"vkms.ko", b"timed")
        base = first + gzip.compress(old + end)
        sha = lambda body: hashlib.sha256(body).hexdigest()
        with patch.dict(inject.__globals__, PANEL633_GUEST=sha(base), TIMED_PANEL=sha(b"timed"),
                        REJECTIONS={"check": sha(b"refuse")}):
            result = inject(base, b"refuse", "check")
            self.assertTrue(result.startswith(first))
            self.assertTrue(gzip.decompress(result[len(first):]).startswith(entry(b"vkms.ko", b"refuse")+end))
            for bad in ((result, b"refuse", "check"), (base, b"wrong", "check"),
                        (base, b"refuse", "prepare")):
                with self.assertRaises(ValueError):
                    inject(*bad)

    def test_validate_and_prepare_faults_are_distinct(self):
        audit = runpy.run_path(str(here / "verify-h4-rejection.py"))
        verify = audit["verify_refusal"]
        warning = (1000, 651, 45, *audit["REASONS"]["check"])
        kernel = b"J72VM reject check pid=651 fb=49 end"
        self.assertEqual(verify("check", kernel, [warning], {}), (651, 49, 45))
        failed = b"J72VM arm prepare pid=651 fb=49 end\nJ72VM reject prepare pid=651 fb=49 end"
        errors = [(1000, 651, 46, 6, b"Failed to commit pset ret=-12\n"),
                  (1000, 651, 47, 6, b"Composite failed for pipeline Virtual-1"),
                  (1000, 651, 48, *audit["REASONS"]["prepare"])]
        counts = {"atomic commit": 1, "composition": 1}
        self.assertEqual(verify("prepare", failed, errors, counts), (651, 49, 48))
        for raw, log, n in ((kernel, errors, counts), (failed*2, errors, counts),
                            (failed.replace(b"fb=49", b"fb=50", 1), errors, counts),
                            (failed.replace(b"651", b"652"), errors, counts),
                            (failed, errors+[warning], counts), (failed, errors[1:], counts),
                            (failed, errors, dict(counts, **{"framebuffer registration": 1}))):
            with self.assertRaises(ValueError):
                verify("prepare", raw, log, n)

    def test_retry_requires_new_validation_and_real_submission(self):
        audit = runpy.run_path(str(here / "verify-h4-rejection.py"))
        verify = audit["client_frames"]
        t = {i: (i*100, i*100+1, i*100+2, i*100+3, i*100+8, 0) for i in range(1, 23)}
        def commit(n, stamp):
            return (2*n, 0x31544b56, *range(stamp, stamp+5))
        rows = [commit(i, i*100+4) for i in t]
        self.assertEqual(verify(t, rows, "check"), (22, None))
        cleanup = [rows[0], commit(2, 150)] + [commit(i+1, i*100+4) for i in range(2, 23)]
        self.assertEqual(verify(t, cleanup, "prepare"), (22, 54/1e6))
        for bad in (rows, cleanup[1:], cleanup+[cleanup[-1]], cleanup[:1]+[commit(2, 203)]+cleanup[2:]):
            with self.assertRaises(ValueError):
                verify(t, bad, "prepare")
        for row in ((0, 0, 202, 203, 208, 0), (200, 201, 0, 203, 208, 0), (200, 201, 202, 205, 208, 0)):
            with self.assertRaises(ValueError):
                verify({**t, 2: row}, cleanup, "prepare")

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
