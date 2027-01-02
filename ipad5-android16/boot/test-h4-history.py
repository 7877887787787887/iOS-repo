"""Regression tests for the default-lock-screen VM and retained startup history."""
from pathlib import Path
import runpy
import unittest

HERE = Path(__file__).resolve().parent
history = runpy.run_path(str(HERE/"audit-h4-history.py"))
build = runpy.run_path(str(HERE/"derive-h4-motion-vm.py"))


class History(unittest.TestCase):
    def test_vm_mapper_stays_out_of_device_package(self):
        baseline, mapped = build["LIFT"], build["REUSE"]
        self.assertEqual(mapped.parent.guest, baseline.ramdisk)
        self.assertEqual(mapped.parent.vendor, baseline.vendor)
        self.assertEqual(mapped.target_system, baseline.target_system)
        self.assertNotEqual(mapped.vendor, baseline.vendor)
        self.assertNotIn(mapped, build["DRIVERS"])
        device = history["load"]("export-h4-bands")
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            device["remove_vm_log_hook"](None, profile=mapped)
        shifted = build["SHIFT"]
        self.assertEqual(shifted.parent.guest, mapped.ramdisk)
        self.assertEqual(shifted.parent.vendor, mapped.vendor)
        self.assertEqual(shifted.target_system, mapped.target_system)
        with self.assertRaisesRegex(ValueError, "Unsupported diagnostic profile"):
            device["remove_vm_log_hook"](None, profile=shifted)

    def test_shared_draws(self):
        def record(frame, count=14, pid=684):
            msg = f"J72Bands shared frame {frame} helper bands {count}"
            return (1000, pid, 10+frame, 4, msg.encode())
        sample = [record(33),record(65)]
        check = history["band_work"]
        self.assertEqual(check(sample+sample), (684,65))
        for invalid in ([],sample[:1],sample+[record(97,32)],sample+[record(33,12)],
                        sample+[record(44)],sample+[record(97,pid=685)]):
            with self.assertRaises(ValueError):
                check(invalid)

    def test_keyboard_grid_pins_and_extent(self):
        grid, solid = build["GRID"], build["SOLID"]
        self.assertEqual(grid.parent.guest, solid.ramdisk)
        self.assertEqual(grid.vendor, solid.vendor)
        self.assertEqual(grid.parent.system, solid.target_system)
        self.assertNotEqual(grid.target_system, grid.parent.system)
        self.assertEqual(grid.outer_block(203309), 212569)
        for n in (187603,220116):
            with self.assertRaisesRegex(ValueError, "system extent"):
                grid.outer_block(n)
        with self.assertRaisesRegex(ValueError, "shifted"):
            history["timing"](dict(trial="651"), dict(events=[["Settings", [[3.,168,168]], 3.07]]), {}, 0)
        with self.assertRaisesRegex(ValueError, "manifest"):
            history["load"]("h4-grid")["manifest"](b"wrong")

    def test_profile_pins(self):
        for version, profile in (("641", build["MOTION"]), ("642", build["HISTORY"]),
                                 ("647", build["LAUNCH"]), ("648", build["DIRECT"]),
                                 ("649", build["SCALE"]), ("650", build["SOLID"]),
                                 ("651", build["GRID"]), ("652", build["BANDS"]),
                                 ("654", build["SHADE"]), ("656", build["LIFT"]),
                                 ("658", build["REUSE"]), ("659", build["SHIFT"])):
            self.assertEqual(history["keyguard"]["GUESTS"][profile.ramdisk], version)
            self.assertEqual(tuple(sorted(set(profile.changes))), profile.changes)
            with self.assertRaisesRegex(ValueError, "Unexpected VM input"):
                build["pack"](b"wrong", b"wrong", profile)
        self.assertTrue(set(build["MOTION"].changes).isdisjoint(build["HISTORY"].changes))
        feedback = history["load"]("h4-feedback")
        for profile in (build["LAUNCH"], build["DIRECT"], build["SCALE"], build["SOLID"]):
            self.assertEqual(profile.parent.system, feedback["SYSTEM"])
            self.assertEqual(profile.parent.guest, feedback["GUEST"])
            self.assertEqual(profile.parent.vendor, build["HISTORY"].vendor)
            with self.assertRaises(ValueError):
                build["ramdisk"](b"wrong", profile)

    def test_raised_premultiplied_taskbar_geometry(self):
        layout = history["load"]("audit-h4-composer")["screen_layout"]
        def plane(z, h, y=0):
            return (z, 196610, 1536, h, 875708993, 6144, 2, 25, 0, y, 1536, y+h)
        base = [plane(0,2048), plane(1,48)]
        self.assertEqual(layout(base+[plane(2,234,1780)]), "raised_premult")
        self.assertEqual(layout(base+[plane(2,234,1814)]), "premult_compact")
        for y in (1779,1781):
            self.assertEqual(layout(base+[plane(2,234,y)]), "other")
        for field in (4,5,6,7,8,10):
            bad = list(base[0])
            bad[field] ^= 1
            self.assertNotEqual(layout([tuple(bad),base[1],plane(2,234,1780)]),
                                "raised_premult")

    def test_lock_prompt_must_have_a_matching_direct_present(self):
        api = history["load"]("audit-h4-composer")
        def plane(z,h,y=0):
            return (z, 4 << 16 | 2, 2160 if not z else 1536,h,
                    int.from_bytes(b"AB24", "little"),8704 if not z else 6144,2,
                    59 if not z else 25,0,y,1536,min(y+h,2048))
        lock = [plane(0,2400),plane(1,48),plane(2,2048),plane(3,252,1796)]
        layout = api["screen_layout"]
        self.assertEqual(layout(lock), "shade")
        self.assertEqual(layout(lock[:-1]+[plane(3,252,1814)]), "shade")
        self.assertEqual(layout(lock[:-1]+[plane(3,252,1813)]), "other")
        self.assertEqual(layout(lock[:-1]+[plane(3,234,1814)]), "shade")
        show = [(v[0],5 << 16 | 2,*v[2:]) for v in
                [lock[0],plane(1,2048),plane(2,48),plane(3,2048),plane(4,252,1796)]]
        self.assertEqual(layout(show), "shade_app")
        boot = dict(frames=[[1.,2],[2.,4],[3.,6]],locked=1.,home=3.)
        trace = [[2*n,0x31544b56,*(100*n+j for j in range(5))] for n in range(1,4)]
        records = {n: (100*n-20,100*n-10,0,100*n-5,100*n+5,0) for n in (1,2)}
        check = api["shade_frames"]
        layers = {1:lock, 2:show}
        self.assertEqual(check(records, trace, layers, boot)["with_app"], 1)
        for bad in ({**records, 1:(80,90,91,95,105,0)}, {**records, 5:records[1]}, {1:records[1]}):
            with self.assertRaises(ValueError):
                check(bad, trace, layers, boot)
        with self.assertRaises(ValueError):
            check(records, trace, {1:lock,2:lock[:-1]}, boot)

    def test_new_paths_require_matching_geometry_and_direct_submissions(self):
        composer = history["load"]("audit-h4-composer")
        def plane(z, h, y=0, *, wall=False, app=False, fade=False):
            return (z, 4 << 16 | 2, 2160 if wall else 1536, h,
                    int.from_bytes(b"XB24" if app else b"AB24", "little"),
                    8704 if wall else 6144, 1 if app else 2,
                    59 if wall else 24 if fade else 25, 0, y, 1536, min(y+h, 2048))
        drawer = [plane(0,2400,wall=True), plane(1,2048), plane(2,48), plane(3,252,1796)]
        fade = [plane(0,2048,app=True), plane(1,2048,fade=True), plane(2,48), plane(3,234,1814)]
        layout = composer["screen_layout"]
        self.assertEqual(layout(drawer), "home_initial")
        self.assertEqual(layout(drawer[:3]+[plane(3,268,1796)]), "home_clipped")
        self.assertEqual(layout(drawer[:3]+[plane(3,268,1795)]), "other")
        self.assertEqual(layout(fade), "fade_compact")
        self.assertEqual(layout(fade[:1]+[plane(1,2047,fade=True)]+fade[2:]), "other")
        layers = {n: (drawer if n == 1 else fade) for n in range(1,5)}
        data = dict(events=[[name, [[3*i,0,0]], 3*i+.1]
                            for i,name in enumerate(("Apps","Settings","Files","Clock"))],
                    frames=[(3*n-2.8,2*n) for n in layers])
        records = {n: (100*n-20, 100*n-10, 0, 100*n-5, 100*n+5, 0) for n in layers}
        trace = [[2*n,0x31544b56,*(100*n+j for j in range(5))] for n in layers]
        check = composer["launch_frames"]
        self.assertEqual(check(records, trace, layers, data)["Files"]["new_path"], 1)
        for invalid in ({**records, 5: records[1]}, {**records, 1: (80,90,92,95,105,0)}):
            with self.assertRaises(ValueError):
                check(invalid, trace, layers, data)
        with self.assertRaises(ValueError):
            check(records, trace[:-1], layers, data)
        with self.assertRaisesRegex(ValueError, "scaled launch"):
            check(records, trace, layers, data, require_scale=True)
        def scaled(x=30, y=40, flags=27, right=1506, bottom=2008):
            fg = (*plane(2, 2048)[:7], flags, x, y, right, bottom)
            return [(r[0], 5 << 16 | 2, *r[2:]) for r in
                    [*drawer[:2], fg, plane(3, 48), plane(4, 268, 1780)]]
        for flags in (26, 27):
            self.assertEqual(layout(scaled(flags=flags)), "scaled_launch")
        raised = fade[:-1]+[plane(3,234,1780)]
        self.assertEqual(layout(raised), "raised_taskbar")
        self.assertEqual(layout(raised[:-1]+[plane(3,234,1779)]), "other")
        rect = scaled()[2][7:]
        paired = [(r[0], 6 << 16 | 2, *r[2:]) for r in [
            *drawer[:2], (*plane(2,2048,app=True)[:7], *rect),
            (*plane(3,2048)[:7], *rect), plane(4,48), plane(5,268,1780)]]
        self.assertEqual(layout(paired), "paired_launch")
        paired[3] = (*paired[3][:-1], 2007)
        self.assertEqual(layout(paired), "other")
        for bad in [scaled(flags=24), scaled(right=1505), scaled(y=46,bottom=2002),
                    scaled(195,260,27,1341,1788), scaled()[:-1]]:
            self.assertEqual(layout(bad), "other")
        for n in (5, 6, 7):
            layers[n] = scaled()
            records[n] = (100*n-20, 100*n-10, 0, 100*n-5, 100*n+5, 0)
            trace.append([2*n,0x31544b56,*(100*n+j for j in range(5))])
            data["frames"].append((3*(n-4)+.4,2*n))
        report = check(records, trace, layers, data, require_scale=True)
        self.assertEqual(report["Clock"]["scale_frames"], 1)
        records[6] = (580, 590, 592, 595, 605, 0)
        with self.assertRaisesRegex(ValueError, "scaled launch for Files"):
            check(records, trace, layers, data, require_scale=True)

    @staticmethod
    def samples():
        return [(2000, 42, seq, 4, name + b": ring buffer is 8 MiB (2 MiB consumed, 76 KiB readable), "
                 b"max entry is 5120 B, max payload is 4068 B\n")
                for seq, name in enumerate((b"main", b"events", b"system"), 101)]

    def test_report(self):
        rows = self.samples()
        self.assertEqual(history["ring_writer"](rows + rows + [(2000, 42, 104, 4, b"")]), 42)

    def test_incomplete_or_conflicting_reports(self):
        rows = self.samples()
        msg = rows[2][-1]
        for invalid in (rows[:2], rows + [(2000, 10, 104, 6, b"failed")],
                        rows + [(2000, 42, 107, 4, msg)], rows[:2] + [(2000, 43, 103, 4, msg)],
                        rows[:2] + [(2000, 42, 103, 4, msg.replace(b"8 MiB", b"256 KiB"))],
                        rows[:2] + [(0, 42, 103, 4, msg)], rows[:2] + [(2000, 42, 101, 4, msg)]):
            with self.assertRaises(ValueError):
                history["ring_writer"](invalid)

    def test_matching_frequency_interval(self):
        check = history["residency"]
        base = [2500000, 2, 500, 10, 5.]
        log = ("CPU policy kHz 2500000 verified residency seconds 65.0 samples "
               f"{base} [2500000, 2, 7000, 10, 70.0]\n")
        check(base, log, 2500000, 64.9)
        for change in (log.replace("65.0", "66.0"), log.replace("500,", "100,"),
                       log.replace("7000", "6800"), log + log, "missing\n"):
            with self.assertRaises(ValueError):
                check(base, change, 2500000, 64.9)
        with self.assertRaises(ValueError):
            check(base, log, 2500000, 65.1)

    def test_deadlines_and_black_frames(self):
        boot = dict(trial="642", policy_registered=4., boot_checked=19., home=25.,
                    events=[["Swipe", [], 23.]], duration=26.)
        data = dict(events=[["Drawer", [[.5, 192, 410]], 1.]])
        def check(start=boot, focus=25.5, ms=1000., black=0):
            rows = dict(drawer=dict(first_ms=ms, black_frames=black))
            return history["timing"](start, data, rows, focus)
        self.assertEqual(check()["drawer_s"], 27.5)
        retry = dict(events=[*data["events"], ["Retry apps", [[3.4, 192, 410]], 3.5]])
        rows = dict(drawer=dict(first_ms=1000., black_frames=0), retry_home=dict(black_frames=0))
        with self.assertRaisesRegex(ValueError, "Drawer"):
            history["timing"](boot, retry, rows, 25.5)
        for case in (dict(start=dict(boot, trial="640")), dict(start=dict(boot, policy_registered=12)),
                     dict(start=dict(boot, boot_checked=25)), dict(start=dict(boot, home=30)),
                     dict(focus=30), dict(focus=22), dict(ms=3500.), dict(ms=3499.99), dict(black=1)):
            with self.assertRaises(ValueError):
                check(**case)


if __name__ == "__main__":
    unittest.main()
