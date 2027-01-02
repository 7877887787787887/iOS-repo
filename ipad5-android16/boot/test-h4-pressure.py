from pathlib import Path
import runpy
import struct
import unittest


pressure = runpy.run_path(str(Path(__file__).with_name("verify-h4-pressure-vm.py")))
check = pressure["check"]
name = pressure["CONTROLLER"]
role = b"{" + name + b"/com.android.role.controller.service.RoleControllerServiceImpl}"
events = [(92, 1014, 10023, b"service", role), (95, 1014, None, None, None)]
starts = [(1000, 811, 93, 4, b"Start proc 1014:" + name + b"/u0a23 for service " + role)]
init = [(1069, 452, 108+i, 4, msg) for i, msg in enumerate(pressure["MONITORS"])]
kill = b"Kill 'com.android.provision' (1501), uid 10057, oom_score_adj 925 to free 100000kB rss"


class PressureChecks(unittest.TestCase):
    def test_pressure_join_requires_identical_monitor_and_rejects_conflicts(self):
        join = pressure["join_pressure"]
        later = (1069, 452, 115, 4, kill)
        done = {init[1], later}
        self.assertEqual(join(set(), done), done)
        merged = join(set(init), done)
        self.assertEqual(check(811, events, starts, merged)[-1], 1)
        with self.assertRaisesRegex(ValueError, "Missing shared"):
            join(set(init), {later})
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            join(set(init), done | {(*init[0][:4], b"other")})
        with self.assertRaisesRegex(ValueError, "Multiple LMKD"):
            check(811, events, starts, join(set(init), {init[1], (1069, 453, 115, 4, kill)}))
        with self.assertRaisesRegex(ValueError, "foreground kill"):
            check(811, events, starts, join({init[1], (*later[:4], kill.replace(b"925", b"0"))}, set(init)))

    def test_service_and_text_cross_different_page_boundaries(self):
        decoder = pressure["ui"]["decoder"]
        page = 16384
        header = decoder["HEADER"]

        def record(seq, data, tid=832):
            return header.pack(1000, 811, tid, seq, 12, 10*seq, len(data)) + data

        def string(value):
            return struct.pack("<BI", 2, len(value)) + value

        def fixture(*, duplicate_event=False, duplicate_text=False, wrong_thread=False,
                    changed=False, corrupt=False, missing=False, stale=False):
            mem = bytearray(9*page)
            body = (struct.pack("<IBBBiBiBi", 30014, 3, 6, 0, 0, 0, 1014, 0, 10023)
                    + string(name) + string(b"service") + string(role))
            bound = record(95, struct.pack("<IBBBiBi", 30010, 3, 3, 0, 0, 0, 1014) + string(name))
            next_event = record(201 if stale else 94, struct.pack("<IBB", 30011, 3, 1))
            start = record(92, body)
            cut = len(start) - len(role) + 15
            mem[page-cut:page] = start[:cut]
            # The adjacent physical page contains a plausible but wrong name.
            mem[page:page+len(start)-cut] = start[cut:].replace(b"Impl", b"Fake")
            tail = start[cut:] + next_event
            if changed:
                tail = tail.replace(b"Impl", b"Fake")
            mem[2*page:2*page+len(tail)] = tail
            if duplicate_event:
                mem[3*page:3*page+len(tail)] = tail
            mem[4*page:4*page+len(bound)] = bound
            launch = record(93, b"\x04ActivityManager\0" + starts[0][4] + b"\0",
                            850 if wrong_thread else 832)
            mem[5*page-len(launch)+3:5*page] = launch[:-3]
            text = launch[-3:] + record(94, b"\x05ActivityManager\0process ready\0",
                                        850 if wrong_thread else 832)
            if corrupt:
                text = b"X}\0" + text[3:]
            if not missing:
                mem[6*page:6*page+len(text)] = text
            if duplicate_text:
                mem[7*page:7*page+len(text)] = text
            return bytes(mem)

        def validate(mem):
            return check(811, *decoder["controller_records"](mem, 811, name), init)

        self.assertEqual(validate(fixture()), (1014, 95, 452, 109, 0))
        for option in ("duplicate_event", "duplicate_text", "wrong_thread", "changed",
                       "corrupt", "missing", "stale"):
            with self.subTest(option=option), self.assertRaises(ValueError):
                validate(fixture(**{option: True}))

    def test_rotated_activity_log_needs_positive_corroboration(self):
        later = [(1000, 811, 159, 4, b"freezing 1014 " + name)]
        self.assertEqual(check(811, events, later, init), (1014, 95, 452, 109, 0))
        for bad in ([], later + [(1000, 811, 75, 4, b"pre-boot")],
                    [(1000, 811, 159, 4, b"freezing 1015 " + name)]):
            with self.assertRaises(ValueError):
                check(811, events, bad, init)

    def test_order_and_background_reclaim(self):
        self.assertEqual(check(811, events, starts, init + [(1069, 452, 126, 4, kill)]),
                         (1014, 95, 452, 109, 1))
        for missing in ([], init[:1], init[1:], [init[0], (1069, 460, *init[1][2:])],
                        [init[0], (1069, 452, 107, *init[1][3:])]):
            with self.assertRaises(ValueError):
                check(811, events, starts, missing)

    def test_only_report_matching_lmkd_rows(self):
        reported = pressure["pressure_report"]
        full = kill + b", 5408kB swap; reason: low watermark is breached"
        row = (1069, 452, 138, 4, full)
        info = check(811, events, starts, init+[row])
        self.assertEqual(reported(init+[row, row], info),
                         [dict(seq=138, process="com.android.provision", adj=925,
                               rss_kb=100000, swap_kb=5408, reason="low watermark is breached")])
        self.assertEqual(reported([(*row[:-1], kill)], info), [dict(seq=138, incomplete=True)])
        for bad in ([], [(1069, 453, *row[2:])], [(1069, 452, 109, 4, full)],
                    [(*row[:3], 3, full)], [row, (*row[:-1], kill)]):
            with self.assertRaises(ValueError):
                reported(bad, info)

    def test_controller_restart_and_failure(self):
        for bad in (events[:1], events + [(123, 1215, 10023, b"service", role)]):
            with self.assertRaises(ValueError):
                check(811, bad, starts, init)
        with self.assertRaises(ValueError):
            check(811, events, starts + [(1000, 811, 221, 4, name + b" has died")], init)
        with self.assertRaises(ValueError):
            check(811, events, [(1000, 812, 93, 4, starts[0][-1])], init)

    def test_kills_are_attributed(self):
        for seq, msg in ((99, kill), (155, kill[:19]), (155, kill.replace(b"925", b"100")),
                         (155, kill.replace(b"10057", b"10023")),
                         (155, kill.replace(b"1501", b"1014")),
                         (155, kill.replace(b"com.android.provision", name))):
            with self.assertRaises(ValueError):
                check(811, events, starts, init + [(1069, 452, seq, 4, msg)])


if __name__ == "__main__":
    unittest.main()
