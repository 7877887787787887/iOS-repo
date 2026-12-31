"""Check the timing and order of captions independently of FFmpeg."""
from pathlib import Path
import runpy
import unittest

render = runpy.run_path(str(Path(__file__).with_name("render-h4-tour.py")))
actions = ("Apps", "Settings", "Scroll down", "Scroll up", "Home", "Files", "Home", "Clock", "Home")
events = [(action, [(t, 100, 150)], t + .08) for t, action in enumerate(actions, 1)]


class GuidedTour(unittest.TestCase):
    def test_scroll_labels_follow_input(self):
        captions = render["guide"](events, 11)
        self.assertIn("PlayResY: 1200", captions)
        self.assertIn("J72t VM", captions)
        self.assertEqual(captions.count("Return home"), 3)
        self.assertIn("0:00:02.65,0:00:03.65", next(line for line in captions.splitlines()
                                                    if line.endswith("Scroll down")))
        self.assertIn("0:00:08.65,0:00:11.00", next(line for line in captions.splitlines()
                                                    if line.endswith("09  /  09")))

    def test_wrong_tour_rejected(self):
        for data, end in [(events[:-1], 11), (events[::-1], 11), (events, 8)]:
            with self.assertRaises(ValueError):
                render["guide"](data, end)


if __name__ == "__main__":
    unittest.main()
