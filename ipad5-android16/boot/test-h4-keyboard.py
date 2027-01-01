"""Offline checks for the H4 keyboard, process history and mapper timing observers."""
from pathlib import Path
import runpy
import struct
import unittest

here = Path(__file__).resolve().parent
keyboard = runpy.run_path(str(here / "test-h4-keyboard-vm.py"))
mapper = runpy.run_path(str(here / "verify-pvr-cold-vm.py"))


class Keyboard(unittest.TestCase):
    def test_keyboard_start_split_inside_event_tag(self):
        history = keyboard["keyboard_history"]
        pack = keyboard["ui"]["decoder"]["HEADER"].pack
        name = b"com.android.inputmethod.latin"
        component = b"{" + name + b"/" + name + b".LatinIME}"
        body = struct.pack("<IBBBiBiBi", 30014, 3, 6, 0, 0, 0, 1424, 0, 10064)
        for part in (name, b"service", component):
            body += struct.pack("<BI", 2, len(part)) + part
        text = (b"\x04ActivityManager\0Start proc 1424:" + name + b"/u0a64 for service " + component + b"\0")
        bound = struct.pack("<IBBBiBiBI", 30010, 3, 3, 0, 0, 0, 1424, 2, len(name)) + name
        def entry(seq, data):
            return pack(1000, 833, 867, seq, 600, seq*100, len(data)) + data
        end = (12175, 1424, None, None, None)
        for cut in (1, 2, 3):
            mem = bytearray(65536)
            for offset, item in ((256, entry(12150, text)), (768, entry(12175, bound))):
                mem[offset:offset+len(item)] = item
            start = 16384-30-cut
            mem[start:16384] = entry(12148, body)[:30+cut]
            tail = body[cut:] + entry(12154, b"next")
            mem[32768:32768+len(tail)] = tail
            self.assertEqual(history(mem, 833), [(12148, 1424, 10064, b"service", component), end])
            for i in (256+8, 256+30+len(text)-4, start, start+12, 16383, 32768,
                      32768+17-cut, 32768+len(body)-cut+12):
                bad = bytearray(mem)
                bad[i] ^= 128
                self.assertEqual(history(bad, 833), [end], (cut, i))
            mem[49152:49152+len(tail)] = tail
            self.assertEqual(history(mem, 833), [end])

    def test_second_show_diagnostic_requires_both_writers_and_both_outcomes(self):
        seen = {(10072, 1329, b"first")}
        tag = b"com.android.launcher3:3d09dd9e: "
        rows = [(10072, 1329, 15650, 4, tag + b"onRequestShow at ORIGIN_CLIENT reason SHOW_SOFT_INPUT fromUser true\n"),
                (10072, 1329, 15657, 4, tag + b"onCancelled at PHASE_CLIENT_ON_CONTROLS_CHANGED"),
                (10072, 1329, 15662, 4, tag + b"onShown"),
                (1000, 838, 15663, 4, tag + b"setFinished on previously finished token at PHASE_NOT_SET with STATUS_SUCCESS")]
        check = keyboard["repeated_finish"]
        self.assertFalse(keyboard["ime_shown"](rows))
        self.assertEqual(check(reversed(rows), seen, 838, 15649)[2], (15650, 15657, 15662, 15663))
        for i in range(len(rows)):
            self.assertIsNone(check(rows[:i] + rows[i+1:], seen, 838, 15649))
        self.assertIsNone(check(rows, set(), 838, 15649))
        self.assertIsNone(check(rows, seen, 839, 15649))
        self.assertIsNone(check(rows, seen, 838, 15650))
        for msg in (b"onFailed", b"onCancelled at PHASE_CLIENT_ALREADY_HIDDEN", b"onTimeout"):
            self.assertIsNone(check([rows[0], (*rows[1][:4], tag + msg), *rows[2:]], seen, 838, 15649))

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

    def test_server_reissued_show_requires_both_tokens_and_matching_processes(self):
        rows = [
            (10072, 1333, 13269, 4, b"com.android.launcher3:62cb9f92: onRequestShow at "
                                   b"ORIGIN_CLIENT reason SHOW_SOFT_INPUT fromUser true\n"),
            (1000, 842, 13664, 4, b"com.android.launcher3:62cb9f92: onCancelled at "
                                 b"PHASE_WM_POST_LAYOUT_NOTIFY_CONTROLS_CHANGED"),
            (1000, 842, 13668, 4, b"system_server:e757a751: onRequestShow at ORIGIN_SERVER "
                                 b"reason CONTROLS_CHANGED fromUser false\n"),
            (10072, 1333, 13815, 4, b"system_server:e757a751: onShown"),
        ]
        match = keyboard["reissued_ime_shows"]
        token = 10072, 1333, b"62cb9f92"
        self.assertFalse(keyboard["ime_shown"](rows))
        self.assertEqual(match(reversed(rows), 842), {13815: token})
        self.assertFalse(match(rows, 843))
        for i, row in enumerate(rows):
            self.assertFalse(match(rows[:i]+rows[i+1:], 842))
            for j, field in enumerate(row):
                damaged = list(row)
                damaged[j] = field+b"!" if j == 4 else 0
                self.assertFalse(match(rows[:i]+[tuple(damaged)]+rows[i+1:], 842))
        self.assertFalse(match(rows+[(1000, 842, 13666, 4, b"other:abc: onFailed")], 842))
        for i in (1, 3):
            changed = list(rows)
            changed[i] = (*rows[i][:4], rows[i][4].replace(b"7a751", b"7a752").replace(b"9f92", b"9f93"))
            self.assertFalse(match(changed, 842))
        hidden = [(10072, 1333, 14100, 4, b"com.android.launcher3:abc: onRequestHide at ORIGIN_CLIENT "
                                         b"reason HIDE_SOFT_INPUT_BY_INSETS_API fromUser false\n"),
                  (10072, 1333, 14102, 4, b"com.android.launcher3:abc: onHidden")]
        self.assertTrue(keyboard["ime_hidden"](rows+hidden, {token}, 842, 1512))
        self.assertFalse(keyboard["ime_hidden"](rows[:-1]+hidden, {token}, 842, 1512))

    def test_hide_requires_confirmed_show_and_matching_writer(self):
        shown = {(10071, 1403, b"abc")}
        rows = [
            (10071, 1403, 43, 4, b"com.android.launcher3:abc: onShown"),
            (10071, 1403, 51, 4, b"com.android.launcher3:def: onRequestHide at ORIGIN_CLIENT "
                                 b"reason HIDE_SOFT_INPUT_BY_INSETS_API fromUser false\n"),
            (1000, 837, 54, 4, b"system_server:123: onRequestHide at ORIGIN_SERVER "
                               b"reason IME_REQUESTED_CHANGED_LISTENER fromUser false\n"),
            (10064, 1512, 55, 4, b"system_server:123: onHidden")]
        hidden = keyboard["ime_hidden"]
        self.assertTrue(hidden(reversed(rows), shown, 837, 1512))
        self.assertTrue(hidden(rows[:2] + [(10071, 1403, 53, 4, b"com.android.launcher3:def: onHidden")],
                               shown, 837, 1512))
        for i in range(len(rows)):
            self.assertFalse(hidden(rows[:i] + rows[i+1:], shown, 837, 1512))
        self.assertFalse(hidden(rows, set(), 837, 1512))
        self.assertFalse(hidden(rows, shown, 836, 1512))
        self.assertFalse(hidden(rows, shown, 837, 1511))
        for row in [(10064, 1512, 50, 4, b"system_server:123: onHidden"),
                    (10064, 1512, 55, 4, b"system_server:122: onHidden")]:
            self.assertFalse(hidden(rows[:-1] + [row], shown, 837, 1512))

    def test_keyboard_restart_is_a_failure_even_when_typing_recovers(self):
        check = keyboard["verify_ime"]
        message = (b"Start proc 1526:com.android.inputmethod.latin/u0a63 for service "
                   b"{com.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME}")
        start = 1000, 838, 11831, 4, message
        self.assertEqual(check([start, start], 838), 1526)
        events = [(11830, 1526, 10063, b"service", message[message.index(b"{"):]),
                  (11839, 1526, None, None, None)]
        self.assertEqual(check([], 838, events), 1526)
        self.assertEqual(check([start], 838, events), 1526)
        for bad in (events[:1], events[1:], events + [(11840, 1580, None, None, None)],
                    [events[0], (11839, 1527, None, None, None)]):
            with self.assertRaises(ValueError):
                check([start], 838, bad)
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
        for prefix in (True, False):
            self.assertFalse(keyboard["clock_result"]("AR24", blank, prefix))
        self.assertFalse(keyboard["dismissed"]("AR24", blank))

    def test_clock_needs_one_launch_display_and_delivered_focus(self):
        check = keyboard["verify_clock"]
        start = (1000, 835, 15152, 4,
                 b"START u0 {act=android.intent.action.MAIN cat=[android.intent.category.LAUNCHER] "
                 b"flg=0x10200000 xflg=0x4 cmp=com.android.deskclock/.DeskClock bnds=[178,222][375,537]}")
        displayed = (1000, 835, 15510, 4,
                     b"Displayed com.android.deskclock/.DeskClock for user 0: +2s545ms")
        channel = b"1c6a190 com.android.deskclock/com.android.deskclock.DeskClock"
        focus = (15662, b"Focus entering ", channel)
        rows = [start, displayed]
        self.assertEqual(check([displayed, start, start], [focus], 835, 7777),
                         (15152, 15510, 15662))
        for events in ([], [(15151, *focus[1:])], [(15662, b"Focus request ", channel)],
                       [(15662, focus[1], channel + b"Other")]):
            with self.assertRaises(ValueError):
                check(rows, events, 835, 7777)
        wrong = start[-1].replace(b"deskclock/.DeskClock", b"calendar/.AllInOneActivity")
        for invalid in ([start], [displayed], [start, (1000, 836, *displayed[2:])],
                        [start, (10042, *displayed[1:])], [start, (1000, 835, 9911, *displayed[3:])],
                        [*rows, (1000, 835, 15002, 4, wrong)],
                        [*rows, (1000, 835, 15002, 4, start[-1])]):
            with self.assertRaises(ValueError):
                check(invalid, [focus], 835, 7777)
        with self.assertRaises(ValueError):
            check(rows, [focus], 835, 15152)

    def test_experimental_search_rejects_unmatched_launcher(self):
        press = runpy.run_path(str(here / "h4-press.py"))
        with self.assertRaises(ValueError):
            press["instant_search"](b"unknown")
        with self.assertRaises(ValueError):
            press["inventory"](here, immediate=True, search=True)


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
