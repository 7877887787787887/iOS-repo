"""Offline checks for the H4 keyboard, process history and mapper timing observers."""
from pathlib import Path
import runpy
import unittest

here = Path(__file__).resolve().parent
keyboard = runpy.run_path(str(here / "test-h4-keyboard-vm.py"))
mapper = runpy.run_path(str(here / "verify-pvr-cold-vm.py"))


class Keyboard(unittest.TestCase):
    def test_chapters_group_keystrokes_and_require_full_sequence(self):
        render = runpy.run_path(str(here / "render-h4-tour.py"))
        names = (["Apps", "Focus"] + ["Search"]*5 + ["Delete"] + ["Clear"]*4 +
                 ["Focus"] + ["Retype"]*5 + ["Clock", "Done", "Home"])
        events = [(name, [(i, 50, 50)], i + .1) for i, name in enumerate(names, 1)]
        starts, captions = render["timeline"](events, 23)
        self.assertEqual(starts, [0, 1, 2, 3, 8, 9, 13, 14, 19, 20, 21, 23])
        self.assertEqual(captions[7], "Type Clock again")
        self.assertIn("10  /  10", render["guide"](events, 23))
        self.assertIn("Repeat search", render["wide_guide"](events, 23))
        with self.assertRaises(ValueError):
            render["timeline"](events[:3] + events[4:], 23)

    def test_show_ack_matches_process_and_request(self):
        token = b"com.android.launcher3:abc: "
        start = 10071, 1403, 40, 4, token + b"onRequestShow at ORIGIN_CLIENT reason SHOW_SOFT_INPUT fromUser true\n"
        end = 10071, 1403, 43, 4, token + b"onShown"
        shown = keyboard["ime_shown"]
        self.assertEqual(shown([end, start, end]), {(10071, 1403, b"abc")})
        self.assertFalse(shown([start, (*start[:2], 41, 4, token + b"onCancelled at PHASE_CLIENT"), end]))
        for k, v in enumerate((10072, 1404, 38, 5, b"com.android.launcher3:def: onShown")):
            self.assertFalse(shown([start, (*end[:k], v, *end[k+1:])]))

    def test_keyboard_restart_is_a_failure_even_when_typing_recovers(self):
        check = keyboard["verify_ime"]
        message = (b"Start proc 1526:com.android.inputmethod.latin/u0a63 for service "
                   b"{com.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME}")
        start = 1000, 838, 11831, 4, message
        self.assertEqual(check([start, start], 838), 1526)
        for detail in (b"Process com.android.inputmethod.latin (pid 1526) has died: fg  IMPB",
                       b"Scheduling restart of crashed service com.android.inputmethod.latin/.LatinIME",
                       message.replace(b"1526", b"1708")):
            with self.assertRaises(ValueError):
                check([start, (1000, 838, 12411, 4, detail)], 838)
        with self.assertRaises(ValueError):
            check([start], 834)

    def test_empty_plane_never_confirms_input(self):
        blank = bytes(384*512*3)
        for query in ("", "Clock", "Cloc"):
            self.assertFalse(keyboard["keyboard"]("AR24", blank, query))
        self.assertFalse(keyboard["dismissed"]("AR24", blank))


class MapperTiming(unittest.TestCase):
    def test_delayed_and_undelayed_queries(self):
        wait = b"first=1 limit_ms=150 elapsed_us=83063 result=resolved"
        rows = [(1000, 1494, 10898, 4, b"J72M5Time", wait),
                (1000, 1494, 10899, 4, b"J72Sphal", b"PASS real AHB and declared mapper via SPHAL namespace"),
                (1000, 1495, 10901, 4, b"J72M5Time", wait),
                (1000, 1495, 10902, 4, b"J72PvrBridge", b"PASS ICD mapper lookup real AHB valid and wrong-pitch rejected"),
                (10044, 2039, 14955, 4, b"J72M5Time", wait),
                (10044, 2039, 15056, 4, b"J72AppPvrBridge",
                 b"PASS app ICD mapper lookup valid and wrong-pitch rejected uid=10044")]
        check = mapper["check"]
        self.assertEqual(len(check(rows, "delay")), 3)
        for i in range(len(rows)):
            with self.assertRaises(ValueError):
                check(rows[:i] + rows[i+1:], "delay")
        with self.assertRaises(ValueError):
            check(rows, "control")
        with self.assertRaises(ValueError):
            check([*rows[:-1], (10044, 2038, *rows[-1][2:])], "delay")
        early = [(*rows[0][:-1], wait.replace(b"83063", b"8000")), *rows[1:]]
        self.assertEqual(len(check(early, "cold")), 3)
        with self.assertRaises(ValueError):
            check(early, "delay")


if __name__ == "__main__":
    unittest.main()
