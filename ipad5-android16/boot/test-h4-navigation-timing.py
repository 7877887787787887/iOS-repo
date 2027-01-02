"""Regression checks for the launch-to-interaction observer."""
from pathlib import Path
import runpy
import unittest
from unittest.mock import patch


here = Path(__file__).parent
observer = runpy.run_path(str(here / 'test-h4-prime-navigation.py'))
decoder = runpy.run_path(str(here / 'read-vm-logd.py'))
timed = observer['timed_results']
button_row = runpy.run_path(str(here / 'h4-input-check.py'))['drawer_home_row']


class DrawerTest(unittest.TestCase):
    # Thresholded 15-pixel strips from the two virtual drawer layouts.
    glyphs = {
        459: [[512, 1920, 2016, 2032, 2040, 2032, 1984, 1792, 512],
              [480, 1008, 2040, 2040, 2040, 2040, 2040, 1008, 192],
              [0] + [2040] * 7],
        498: [[512, 1920, 1984, 2032, 2040, 2032, 1984, 1792],
              [224, 1008, 2040, 2040, 2040, 2040, 1016, 1008],
              [0] + [2040] * 6 + [1016]],
    }

    def frame(self, rows):
        rgb = bytearray([180]) * (384 * 512 * 3)
        for y in rows:
            for x, shape in zip((268, 302, 336), self.glyphs[y]):
                for r, mask in enumerate(shape, y - 4):
                    for bit in range(15):
                        if mask & (1 << bit):
                            offset = (384 * r + x - 7 + bit) * 3
                            rgb[offset:offset+3] = bytes([255 if y == 459 else 0]) * 3
        return bytes(rgb)

    def test_visible_button_required(self):
        with self.assertRaisesRegex(ValueError, 'rendered app drawer'):
            button_row('AR24', self.frame([498]))
        with patch.dict(button_row.__globals__, drawer=lambda fmt, rgb: True):
            for y in (459, 498):
                self.assertEqual(button_row('AR24', self.frame([y])), y)
            for rows in ([], [459, 498]):
                with self.assertRaisesRegex(ValueError, 'ambiguous'):
                    button_row('AR24', self.frame(rows))


class LaunchTest(unittest.TestCase):
    def setUp(self):
        names = ['drawer', 'return']
        for trip in [('apps', 'settings', 'leave'), ('filemenu', 'files', 'fileexit')]:
            for suffix in ('', '2'):
                names.extend(name + suffix for name in trip)
        for app in ('Settings', 'Files', 'Clock', 'Search'):
            names.extend(['tap' + app, 'home' + app])
        self.rows = {name: dict(input_since_boot_ms=25000 + i * 6000, match_ms=750.2)
                     for i, name in enumerate(names)}

    def test_launch_origin_and_boundary(self):
        self.assertEqual(timed(self.rows, 23000, 24000)['drawer'], 25750.2)
        self.rows['drawer']['match_ms'] = 4999.8
        self.assertEqual(timed(self.rows, 23000, 24000)['drawer'], 29999.8)
        for late in [4999.9, 5000, 5000.1]:
            self.rows['drawer']['match_ms'] = late
            with self.assertRaisesRegex(ValueError, 'Drawer target'):
                timed(self.rows, 23000, 24000)

    def test_missing_and_misordered(self):
        with self.assertRaises(ValueError):
            timed(self.rows, 24001, 24000)
        with self.assertRaises(ValueError):
            timed(self.rows, 23000, 25001)
        self.rows['return']['input_since_boot_ms'] = 25700
        with self.assertRaises(ValueError):
            timed(self.rows, 23000, 24000)
        del self.rows['return']
        with self.assertRaisesRegex(ValueError, 'navigation evidence'):
            timed(self.rows, 23000, 24000)

    def test_invalid_target(self):
        for value in (None, False, -2, 0, float('nan'), float('inf'), '42'):
            self.rows['homeSearch']['match_ms'] = value
            with self.assertRaisesRegex(ValueError, 'homeSearch'):
                timed(self.rows, 23000, 24000)

    def test_enforcing_boot_required(self):
        records = [b'\xff\xff?Run /j72t-preinit as init process',
                   b'\xff\xff?audit: type=1404 audit(2.336:3): enforcing=1 old_enforcing=0 auid=4294967295',
                   b'\xff\xff?init: processing action (sys.boot_completed=1) from (/system/etc/init/)']
        ring = b'\n'.join(records)
        self.assertEqual(observer['require_boot'](ring, decoder), ring)
        for i in range(len(records)):
            with self.assertRaises(ValueError):
                observer['require_boot'](b'\n'.join(records[:i] + records[i+1:]), decoder)
        copy = b'<6>[    0.218863] ' + records[0][3:] + b'\0'
        padded = copy + bytes(1000100) + ring
        self.assertTrue(observer['require_boot'](padded, decoder).endswith(ring))
        for bad in (ring + records[0], copy + ring[3:], ring.replace(b'enforcing=1', b'enforcing=0'),
                    ring.replace(b'\xff\xff?init:', b'<14>init:'), b''.join(reversed(records)),
                    records[0] + records[2] + records[1]):
            with self.assertRaises(ValueError):
                observer['require_boot'](bad, decoder)


if __name__ == '__main__':
    unittest.main()
