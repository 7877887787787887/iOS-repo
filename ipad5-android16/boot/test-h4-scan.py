"""Compare the optional VM marker scanner against the reference byte searches."""
import mmap
import os
from pathlib import Path
import random
import re
import runpy
import tempfile
import unittest

decoder = runpy.run_path(str(Path(__file__).with_name("read-vm-logd.py")))
offsets = decoder["literal_offsets"]
native = decoder["native_find"]


class MarkerSearch(unittest.TestCase):
    def test_split_panel_requires_identical_gpu_dimensions_and_order(self):
        page = 16384
        header = decoder["HEADER"]
        payload = b"format=1 size=1536x2048 four-corner readback uid=10042\0"
        first = b"\x04J72AppGles\0PASS HardwareBuffer EGL " + payload
        other = b"\x04J72AppGles\0PASS GPU-only EGL " + payload
        a = (10042, 1925, 1925, 15308, 101, 3, len(first))
        b = (10042, 1925, 1925, 15309, 101, 5000000, len(other))
        def read(next_msg=other, following=b, repeat=False, cut=28):
            mem = bytearray(page * 4)
            head = header.pack(*a) + first[:cut]
            tail = first[cut:] + header.pack(*following) + next_msg
            mem[page-len(head):page] = head
            mem[2*page:2*page+len(tail)] = tail
            if repeat:
                mem[3*page:3*page+len(tail)] = tail
            return list(decoder["split_panel_readbacks"](mem, 10042, 1925))
        for cut in (28, 59, len(first)-1):
            self.assertEqual(read(cut=cut), [((b"1", b"1536x2048"), a)])
        self.assertFalse(read(repeat=True))
        for src, dst in ((b"1536", b"1233"), (b"=1 ", b"=5 "), (b"10042", b"10043")):
            self.assertFalse(read(next_msg=other.replace(src, dst)))
        for i in range(5):
            self.assertFalse(read(following=b[:i] + (b[i]+1,) + b[i+1:]))

    def test_gpu_page_continuation_requires_matching_successor(self):
        mem = bytearray(65536)
        first = b"\x04J72AppGles\0PASS GPU-only EGL format=5 size=1536x2048 four-corner readback uid=10044\0"
        next_msg = b"\x04J72AppLayers\0PASS EGL pixels format=22 uid=10044\0"
        entry = 10044, 1958, 1958, 14721, 1798142404, 897782436, len(first)
        after = 10044, 1958, 1958, 14722, 1798142404, 898791602, len(next_msg)
        header = decoder["HEADER"]
        prefix = header.pack(*entry) + first[:-20]
        suffix = first[-20:] + header.pack(*after) + next_msg
        mem[16384-len(prefix):16384] = prefix
        mem[32768:32768+len(suffix)] = suffix
        def read():
            return list(decoder["split_gpu_readbacks"](mem, 10044, 1958))
        self.assertEqual(read(), [((b"5", b"1536x2048"), entry)])
        for i in (0, 20, 24, 28, 32, 40, 48, 50):
            mem[32768+i] ^= 1
            self.assertFalse(read())
            mem[32768+i] ^= 1
        mem[49152:49152+len(suffix)] = suffix
        self.assertFalse(read())

    def test_backend(self):
        self.assertEqual(native is not None, os.environ.get("J72T_VM_NATIVE_SCAN") == "1")

    def check(self, mem, key, start, end):
        hits = []
        pos = start
        while (pos := mem.find(key, pos, end)) >= 0:
            hits.append(pos)
            pos += 1
        self.assertEqual(list(offsets(mem, key, start, end)), hits)
        pattern = re.compile(re.escape(key))
        expected = [x.start() for x in pattern.finditer(mem, start, end)]
        self.assertEqual(list(offsets(mem, key, start, end, pattern=pattern)), expected)

    def test_offset_bounds(self):
        for key, start in ((b"", 0), (b"x", -1)):
            with self.assertRaises(ValueError):
                list(offsets(b"xx", key, start, 3))
        self.assertEqual(list(offsets(b"xx", b"x", 0, 3)), [0, 1])
        self.assertEqual(list(offsets(b"xx", b"x", 3, 4)), [])

    def test_edges(self):
        rng = random.Random(343)
        for key in (b"x", b"aaa", b"aba", b"\0A\0", b"libc\0Fatal signal ",
                    decoder["WINDOW_TAG"], b"SystemUIBootTiming\0", bytes(range(66))):
            for size in range(50):
                for cut in range(size+1):
                    raw = rng.randbytes(cut) + key + rng.randbytes(size-cut)
                    self.check(raw, key, 0, len(raw))
                    self.check(raw, key, 1, len(raw)-1)
            self.check(key*9, key, 0, len(key)*9)
            self.check(b"", key, 0, 0)
            self.check(b"ababa", key, 0, 5)

    def test_batch_boundaries(self):
        for key in (b"x", b"aba", b"libc\0Fatal signal ", bytes(range(66))):
            for length in (63, 64, 65, 127, 128, 129, 201):
                for offset in range(length):
                    raw = bytearray(b"!" * (length + len(key) - 1))
                    raw[offset:offset+len(key)] = key
                    self.check(bytes(raw), key, 0, len(raw))
        self.check(b"a"*200, b"aaa", 3, 200)
        self.check(b"a"*200 + b"aba", b"aba", 0, 203)

    def test_read_only_mapping(self):
        key = b"SystemUIBootTiming\0"
        blob = bytearray(65536)
        for pos in (0, 16377, 32768, len(blob)-len(key)):
            blob[pos:pos+len(key)] = key
        with tempfile.TemporaryFile() as f:
            f.write(blob)
            f.flush()
            with mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as mem:
                for start, end in ((0, len(blob)), (1, len(blob)-1), (16377, 32768)):
                    self.check(mem, key, start, end)
                self.assertEqual(mem[:], blob)
                if native:
                    for args in ((key, -1, 1), (key, 0, len(blob)+1), (key, 20, 19), (b"", 0, 1)):
                        with self.assertRaises(ValueError):
                            native(mem, *args)


if __name__ == "__main__":
    unittest.main()
