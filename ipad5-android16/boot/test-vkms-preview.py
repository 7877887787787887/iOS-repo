"""Synthetic scanout tests for the private portrait VM."""
from pathlib import Path
import runpy
import unittest
import zlib

code = runpy.run_path(str(Path(__file__).with_name("read-vkms-preview.py")))
sample = code["sample"]
header = code["HEADER"]


def frame(fmt=b"XR24", seq=2, fb=5, width=384):
    return (header.pack(seq, b"J72V", width, 512, fmt, fb, 1250000000)
            + b"\x10\x30\xab\x00" * (384 * 512))


class TestFrame(unittest.TestCase):
    def test_pixel_order(self):
        for fmt in (b"XR24", b"AR24", b"XB24", b"AB24"):
            n, fb, fourcc, uptime, rgb = sample(frame(fmt))
            self.assertEqual((n, fb, fourcc, uptime), (1, 5, fmt.decode(), 1.25))
            pixel = b"\xab\x30\x10" if fmt[1:2] == b"R" else b"\x10\x30\xab"
            self.assertEqual(rgb, pixel * (384 * 512))
            data = code["png"](rgb)
            self.assertEqual(zlib.decompress(data[41:-16]), (b"\0" + pixel * 384) * 512)

    def test_no_active_plane(self):
        for f in (frame(seq=0), frame(seq=3), frame(fb=0)):
            self.assertIsNone(sample(f))

    def test_reject_unexpected(self):
        for f in (frame(b"NV12"), frame(width=1024), frame()[:-1]):
            with self.assertRaises(ValueError):
                sample(f)

    def test_change_during_copy(self):
        class Window:
            count = 0
            def __getitem__(self, key):
                self.count += 1
                return frame(seq=2 if self.count < 3 else 4)[key]
        self.assertIsNone(sample(Window()))


if __name__ == "__main__":
    unittest.main()
