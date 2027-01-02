"""Tests for two-vCPU measurements in private J72t KVM runs."""
from pathlib import Path
import runpy
import unittest

host = runpy.run_path(str(Path(__file__).with_name("host-h4-kvm.py")))


class Placement(unittest.TestCase):
    def test_identity_and_topology(self):
        pair = [{"cpu-index": 1, "thread-id": 451}, {"cpu-index": 0, "thread-id": 455}]
        self.assertEqual(host["workers"](pair), [455,451])
        for bad in (pair[:1], pair*2, pair[:1]*2,
                    [pair[0], {"cpu-index": 0, "thread-id": 451}],
                    [pair[0], {"cpu-index": False, "thread-id": 455}]):
            with self.assertRaises(ValueError):
                host["workers"](bad)
        main, cores = host["topology"]("split")
        self.assertEqual(main, {0,1})
        self.assertEqual(cores, ({2},{3}))
        self.assertEqual(host["topology"]("shared")[0], set(range(4)))
        with self.assertRaises(ValueError):
            host["topology"]("unknown")

    @staticmethod
    def fixture():
        origin = 42_000_000_000
        def counter(i):
            time = origin + i*20_000_000
            return [time,i*9_000_000,i*50_000,i*4,i*8_000_000,i*30_000,i*3,time+1000]
        return dict(mode="shared",origin_ns=origin,pid=100,tids=[104,107],
                    samples=[counter(i) for i in range(2001)])

    def test_discontinuous_counters_are_not_zero_wait(self):
        trace = self.fixture()
        check = host["counters"]
        rows = check(trace)
        result = host["interval"](trace,rows,.201,.799)
        self.assertEqual(result["slices"],[120,90])
        self.assertEqual(result["runnable_wait_ms"],[1.5,.9])
        for a,b in ((0,.2),(.7,.7),(.8,43)):
            with self.assertRaises(ValueError):
                host["interval"](trace,rows,a,b)
        for bad in (dict(trace,tids=[104,104]),dict(trace,pid=107),dict(trace,samples=rows[::5]),
                    dict(trace,samples=rows[:45]+rows[:20])):
            with self.assertRaises(ValueError):
                check(bad)
        for col in range(8):
            trace = self.fixture()
            trace["samples"][30][col] = 0
            with self.assertRaises(ValueError):
                check(trace)

    def test_fine_gap_windows_are_bounded_and_match_the_swipe(self):
        trace = dict(self.fixture(), fine=True)
        for row in trace["samples"]:
            row[0] = 42_000_000_000 + (row[0]-42_000_000_000)//4
            row[-1] = row[0] + 1000
        labels = ["Apps","Settings"]+["Scroll down","Scroll up"]*3+["Home"]
        tour = dict(rapid=True, frames=[[2.15,10], [2.183,12]],
                    events=[(label,[[i,5,6]],i+.04) for i,label in enumerate(labels)])
        swipes = {k:dict(gaps=[]) for k in ("down","up","down2","up2","down3","up3")}
        swipes["down"]["gaps"] = [dict(seq=12)]
        def check():
            return host["gap_windows"](trace,dict(duration=1.),tour,swipes)
        self.assertEqual(check()["gaps"][0]["host"]["duration_ms"], 33)
        for invalid in ([[2.15,8], [2.183,12]], [[3.15,10],[3.183,12]],
                        [[2.15,10],[2.183,12],[2.185,12]]):
            original, tour["frames"] = tour["frames"], invalid
            with self.assertRaises(ValueError):
                check()
            tour["frames"] = original
        # Long counter reads outside the selected scope invalidate the
        # full report. A slow read within the route must fail both checks.
        samples = trace["samples"]
        samples[10][-1] += 11_000_000
        del samples[11:13]
        with self.assertRaises(ValueError):
            host["counters"](trace)
        self.assertEqual(len(check()["gaps"]), 1)
        samples[620][-1] += 11_000_000
        del samples[621:623]
        with self.assertRaises(ValueError):
            check()

    def test_window_is_bound_to_first_layout(self):
        trace = self.fixture()
        labels = ["Apps","Settings"]+["Scroll down","Scroll up"]*3+["Home","Files","Home","Clock","Home"]
        rows = {name:dict(first_ms=715.,black_frames=0) for name in ("settings","files","clock")}
        tour = dict(rapid=True,events=[(label,[[i,5,6]],i+.04) for i,label in enumerate(labels)])
        boot = dict(boot_checked=18.,home=24.,duration=25.)
        result = host["windows"](trace,boot,tour,rows)
        self.assertEqual(result["windows"]["Settings"]["duration_ms"],715.)
        for change in (dict(rapid=False),dict(short_trace=True),dict(events=tour["events"][1:])):
            with self.assertRaises(ValueError):
                host["windows"](trace,boot,dict(tour,**change),rows)
        for change in (dict(first_ms=1000.),dict(black_frames=1)):
            with self.assertRaises(ValueError):
                host["windows"](trace,boot,tour,dict(rows,files=dict(rows["files"],**change)))


if __name__ == "__main__":
    unittest.main()
