import runpy
from pathlib import Path
import shutil
import struct
import tempfile
import subprocess
import unittest
from unittest.mock import patch

probe = runpy.run_path(str(Path(__file__).with_name("profile-h4-launch.py")))
events = probe["events"]


def frame(tag=30009, seq=1, name=probe["LAUNCHER"][0], duration=5000):
    payload = (struct.pack("<IBBBiBiBI", tag, 3, 4, 0, 0, 0, 42, 2, len(name)) + name
               + struct.pack("<Bi", 0, duration))
    return probe["HEADER"].pack(1000, 123, 234, seq, 30, 500, len(payload)) + payload


class Test(unittest.TestCase):
    def test_driver_spans_keep_launcher_and_compositor_identities_separate(self):
        decoder = probe["driver_events"]
        entries = [(1000, 706, 70, 4, b"fence 100 20100 12"),
                   (10100, 706, 71, 4, b"draw 200 16200 15500"),
                   (1000, 804, 72, 4, b"sync 100 30100 9")]
        self.assertEqual(decoder(entries, 706), [(200, 16200, 15500, "draw")])
        self.assertEqual(decoder(entries, 706, surfaceflinger=True), [(100, 20100, 12, "fence")])

    def test_slow_driver_calls(self):
        def record(seq, msg, pid=321, uid=10100):
            data = b"\x04J72GpuTime\0" + msg + b"\0"
            return probe["HEADER"].pack(uid, pid, 312, seq, 101, 0, len(data)) + data
        cpu = self.sample(1, 10, 0, "S 4 2 0 1 - -") + self.sample(2, 230, 1, "S 4 3 0 1 - -")
        samples = probe["scheduler_samples"](cpu, 321)
        marks = [(100100000000, 321, "user")]
        report = probe["driver_report"]
        a = record(10, b"release 22010000 22201000 34")
        b = record(11, b"opt 22000000 22060000 12000")
        c = record(12, b"jit 22050000 22100000 25000")
        d = record(13, b"jit 22180000 22240000 16000")
        rows = report(a+b+c+d+b+record(14, b"wrong", pid=12), marks, samples)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[1], "VM GPU release -90.000 to 101.000 ms wall 191.000 ms thread CPU 0.034 ms")
        self.assertEqual(rows[-1], "VM GPU longest retained release 191.000 ms "
                         "overlap with retained compiler calls 111.000 ms")
        for bad in (a+record(10, b"jit 22050000 22100000 25000"),
                    a+record(11, b"sync 22180000 22240000 16000", uid=10101),
                    a+record(11, b"unknown 22000000 22060000 1"), b.replace(b"12000", b"99999"),
                    a.replace(b"22201000", b"21111000"), a.replace(b"22010000", b"12010000")):
            self.assertEqual(report(bad, marks, samples), [])
        self.assertEqual(report(a, marks*2, samples), [])
        self.assertEqual(report(a, marks, []), [])

    @unittest.skipUnless(shutil.which("awk"), "requires awk")
    def test_anonymous_guest_filter(self):
        shell = Path(__file__).with_name("sample-h4-launch.sh").read_text()
        awk = shell.split("""awk -v app="$pid" '""")[1].split("' | log -t J72WakeCPU")[0]
        trace = """TRACE:
app-222 (  222) [000] ..... 23.499001: binder_transaction: dest_thread=0 reply=0 flags=0x10 code=0
app-222 (  222) [000] ..... 23.500001: sched_switch: prev_pid=222 prev_prio=110 prev_state=S ==> next_pid=78
binder-453 (  453) [001] ..... 23.600001: binder_transaction: dest_thread=222 reply=1 flags=0x0 code=0
binder-453 (  453) [001] ..... 23.600011: sched_waking: comm=app pid=222 prio=110 target_cpu=0
RenderThread-76 (  223) [000] ..... 23.700011: tracing_mark_write: B|223|DrawFrames OtherProcess
RenderThread-75 (  222) [000] ..... 24.000011: tracing_mark_write: B|222|DrawFrames PrivateText
RenderThread-75 (  222) [000] ..... 24.100011: tracing_mark_write: B|222|GPU work
RenderThread-75 (  222) [000] ..... 24.300011: tracing_mark_write: E|222
RenderThread-75 (  222) [000] ..... 24.500011: tracing_mark_write: E|222
"""
        result = subprocess.check_output(["awk", "-v", "app=222", awk], input=trace, text=True)
        self.assertEqual(result.splitlines(), ["wait 222 23.500001 23.600011 reply",
                                               "span 222 24.100011 24.300011 render gpu",
                                               "span 222 24.000011 24.500011 render draw",
                                               "end 222 1 3 0 1"])

    def test_wake_context_and_render_spans(self):
        def record(seq, msg, writer=351):
            data = b"\x04J72WakeCPU\0" + msg + b"\n\0"
            return probe["HEADER"].pack(2000, writer, writer, seq, 110, 0, len(data)) + data
        wait = record(10, b"wait 321 22.010000 22.201000 render")
        draw = record(11, b"span 321 22.020000 22.200000 render draw")
        end = record(12, b"end 321 140 2 0 1")
        a = self.sample(1, 10, 0, "S 4 2 0 1 - -")
        b = self.sample(2, 230, 1, "S 4 3 0 1 - -")
        samples = probe["scheduler_samples"](a+b, 321)
        report = probe["wake_report"]
        marks = [(100100000000, 321, "user")]
        self.assertEqual(report(draw+wait+end+wait+record(13, b""), marks, samples), [
            "VM Launcher trace -90.0 to 101.0 ms duration 191.0 ms wake render",
            "VM Launcher trace -80.0 to 100.0 ms duration 180.0 ms render draw"])
        full = wait+draw+end
        for bad in (wait+end, wait+draw, full.replace(b"render draw", b"render leak"),
                    full.replace(b" 2 0 1", b" 2 1 1"), full.replace(b"321", b"322"),
                    full.replace(b"22.201", b"22.001"), full.replace(b"22.201", b"25.201"),
                    wait+draw+record(12, b"end 321 140 2 0 1", 352),
                    full+wait.replace(b"render", b"binder")):
            self.assertEqual(report(bad, marks, samples), [])
        self.assertFalse(report(full, marks*2, samples))
        self.assertFalse(report(full, marks, [samples[0], samples[1]._replace(time_ns=110000000000)]))

    @staticmethod
    def sample(seq, ms, i, values, uid=2000, pid=321, start=1900, uptime=None, newline=True):
        uptime = f"{(22000+ms)/1000:.2f}" if uptime is None else uptime
        data = b"\x04J72LaunchCPU\0" + f"{i} {pid} {uptime} {start} {values}".encode()
        data += b"\n\0" if newline else b"\0"
        return probe["HEADER"].pack(uid, 351, 351, seq, 100, ms*10**6, len(data)) + data

    @unittest.skipUnless(shutil.which("awk"), "needs awk")
    def test_sampler_matches_staged_digest(self):
        stage = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))
        sample = Path(__file__).with_name("sample-h4-launch.sh").read_bytes().replace(b"\r\n", b"\n")
        self.assertEqual(stage["digest"](sample), stage["LAUNCH_SAMPLER"])

    def test_cpu_group_sampler(self):
        shell = Path(__file__).with_name("sample-h4-launch.sh").read_text()
        awk = shell.split("""awk -v uptime=/proc/uptime -v launcher="$pid" '""")[1].split("' | log -t J72Load")[0]
        with tempfile.TemporaryDirectory() as directory:
            def stat(label, pid, ticks, start=10):
                path = Path(directory) / f"sample-{pid}-{ticks}-{start}"
                path.write_text(f"{pid} ({label}) S " + "0 "*10 + f"{ticks} 1 " + "0 "*6 + str(start) + "\n")
                return str(path)
            data = ""
            for i in range(3):
                files = [stat("launcher", 1, i*4), stat("system_server", 2, i*9),
                         stat("surfaceflinger", 3, i*8), stat("other) app", 4, i*7),
                         stat("dex2oat", 6, i*13, i+1)]
                if i != 1:
                    files.append(stat("bootanimation", 5, i*5))
                thread = Path(directory) / "task" / str(i)
                thread.mkdir(parents=True)
                (thread / "stat").write_text("12 (Thread<00>) S " + "0 "*18 + "17\n")
                (thread / "schedstat").write_text(f"{i*23000000} {i*49000000} 2\n")
                files.append(str(thread / "stat"))
                data += f"{22+i*.4:.2f} " + " ".join(files) + "\n"
            output = subprocess.check_output(["awk", "-v", "launcher=1", awk], input=data, text=True)
        suffix = "4 0 4 9 8 " + "0 "*12 + "7 0 0 0 1 23 49"
        self.assertEqual(output.splitlines(), ["1 1 22.00 22.40 " + suffix, "1 2 22.40 22.80 " + suffix])

    def test_process_cpu_uses_paired_clock(self):
        samples = probe["scheduler_samples"](self.sample(1, 10, 0, "S 1 1 0 1 - -")
                                              + self.sample(2, 230, 1, "S 2 2 0 1 - -"), 321)
        def record(seq, msg, writer=450):
            data = b"\x04J72Load\0" + msg + b"\n\0"
            return probe["HEADER"].pack(2000, writer, writer, seq, 110, 0, len(data)) + data
        row = b"321 1 22.00 22.40 98 0 23 3 9" + b" 0"*13 + b" 1 18 10 2 180 120"
        later = b"321 2 22.40 22.81 97 0 25 4 0" + b" 0"*19
        a, b = record(10, row), record(11, later)
        marks = [(100100000000, 321, "user")]
        report = lambda data: probe["load_report"](data, marks, samples)
        self.assertEqual(report(b+a+a), [
            "VM process CPU 1 -100.0 to 300.0 ms CPU-ms launcher=230 server=30 compositor=90",
            "VM Launcher workers 1 render n=1 ran 18 ms queued 10 ms",
            "VM Launcher workers 1 numbered n=2 ran 180 ms queued 120 ms",
            "VM process CPU 2 300.0 to 710.0 ms CPU-ms launcher=250 server=40"])
        skew = a.replace(b"98 0 23", b"98 9 99").replace(b"1 18 10", b"4 18 10")
        self.assertIn("VM process scan 1 duration 90 ms", report(skew))
        self.assertIn("VM Launcher workers 1 render n=4 ran 18 ms queued 10 ms", report(skew))
        for bad in (skew.replace(b"98 9", b"98 1"), a.replace(b"1 18 10", b"9 18 10"),
                    a + record(11, later, 451), a + record(10, later), a + record(11, row),
                    a + b.replace(b"22.40", b"22.39"), a.replace(b" 23 ", b" 99 "),
                    a.replace(b"321", b"322"), a.replace(b" 23 ", b" bad "),
                    record(10, row.replace(b" 2 180", b" 0 180")),
                    record(10, row.replace(b" 2 180", b" 2 9999")),
                    record(10, row.rsplit(b" ", 1)[0]), record(10, row + b" 0")):
            self.assertEqual(report(bad), [])

    def test_scheduler_intervals(self):
        a = self.sample(10, 10, 1, "R 4 2 -2 0 60000000 200000000")
        b = self.sample(11, 240, 2, "S 13 4 -4 1 170000000 290000000")
        marks = [(100100000000, 321, "user")]
        report = probe["scheduler_report"]
        self.assertEqual(report(b + a + b, marks), [
            "VM Launcher CPU -90.0 to 140.0 ms ran 110.0 ms queued 90.0 ms state S nice -4 cpu 1"])
        for invalid in ([], marks * 2, marks + [(100500000000, 432, "activity")]):
            self.assertEqual(report(a+b, invalid), [])
        for bad in (self.sample(10, 240, 2, "R 13 4 0 1 170000000 290000000"),
                    self.sample(11, 240, 2, "S 13 4 -4 1 170000000 290000000", start=2000),
                    self.sample(11, 240, 2, "S 13 4 -4 1 170000000 120000000"),
                    self.sample(11, 240, 2, "S 13 4 -4 1 170000000 290000000", uptime="25.00")):
            self.assertFalse(report(a + bad, marks))

    def test_scheduler_without_schedstat(self):
        a = self.sample(1, 10, 0, "R 9 2 0 0 - -")
        b = self.sample(2, 240, 1, "R 14 3 0 1 - -", newline=False)
        report = probe["scheduler_report"]
        marks = [(100100000000, 321, "user")]
        self.assertIn("ran 6 ticks queued unavailable", report(a+b, marks)[0])
        for bad in (b[:-1], b[1:], b.replace(b"\x04J72", b"\x05J72"),
                    self.sample(2, 240, 1, "R 14 3 0 1 - -", uid=1000),
                    self.sample(2, 240, 1, "R 14 3 0 1 - -", pid=555),
                    self.sample(2, 240, 1, "R 14 3 0 1 80000000 0"),
                    self.sample(2, 240, 1, "R 14 3 0 1 - - junk"),
                    self.sample(2, 240, 2, "R 14 3 0 1 - -")):
            self.assertEqual(report(a+bad, marks), [])

    def test_taskbar_timing(self):
        def record(tag, msg, seq, ms, tid=321, level=3):
            data = bytes([level]) + tag + b"\0" + msg + b"\0"
            return probe["HEADER"].pack(10100, 321, tid, seq, 100, ms*10**6, len(data)) + data
        unlock = record(b"TouchInteractionService", b"onUserUnlocked: userId=0", 10, 22)
        build = record(b"TaskbarManager", b"recreateTaskbarForDisplay: creating taskbar", 11, 97)
        attach = record(b"TaskbarManager", b"setActivity: mActivity=private", 12, 123)
        junk = record(b"TaskbarManager", b"other", 13, 154)
        junk += record(b"TaskbarManager", b"onUserUnlocked displayId=0", 14, 120, tid=322)
        junk += record(b"TaskbarManager", b"onUserUnlocked displayId=0", 15, 127, level=6)
        self.assertEqual(probe["taskbar_report"](unlock+attach+build+build+junk), [
            "VM Quickstep 0.0 ms user", "VM Quickstep 75.0 ms build", "VM Quickstep 101.0 ms activity",
            "VM taskbar intervals incomplete"])
        self.assertEqual(probe["taskbar_report"](build+attach), [])
        self.assertEqual(probe["taskbar_report"](unlock+record(
            b"TaskbarManager", b"onUserUnlocked displayId=0", 10, 30)), [])
        self.assertEqual(probe["taskbar_report"](unlock+record(
            b"TaskbarManager", b"onUserUnlocked displayId=0", 11, 20)), [])

    def test_taskbar_phases(self):
        phases = probe["taskbar_phases"]
        marks = [(int(ms * 10**6), 321, label) for ms, label in zip(
            (0, 91.3, 91.4, 91.5, 1274.6, 1274.8, 2742.7, 2833.5, 2833.6, 4885.1),
            probe["STEPS"], strict=True)]
        expected = [("to-profile", 91.5), ("profile", 1183.1), ("clear", 0.2),
                    ("construct", 1467.9), ("attach", 90.9), ("to-activity", 2051.5)]
        self.assertEqual(phases([(0, 321, "profile")] + marks), expected)
        self.assertEqual(phases(marks[:4] + [(10**9, 321, "grid-ready")] + marks[4:]), expected)
        for bad in (marks[:-1], marks + marks, marks[:2] + marks[3:],
                    marks[:3] + marks[2:], marks[:-1] + [(1, 321, "activity")],
                    marks[:-1] + [(5*10**9, 123, "activity")]):
            self.assertIsNone(phases(bad))

    def test_real_layout_and_duplicate(self):
        self.assertEqual(events(frame() * 2), [(30000000500, "display", 5000)])

    def test_bad_records(self):
        for item in (frame(30008), frame(seq=0), frame(duration=-1), frame(name=probe["APP"]),
                     frame(name=probe["LAUNCHER"][0] + b"2"), frame()[1:], frame()[:-1]):
            self.assertFalse(events(item))
        self.assertFalse(events(struct.pack("<I", 11001) + frame()[4:]))

    def test_rolling_chunks(self):
        callback = (123456, "create", 32)
        display = (123457, "display", 100)
        collect = probe["collect"]
        with patch.dict(collect.__globals__, events=unittest.mock.Mock(
                side_effect=[[callback], [callback], [display]])), patch("time.sleep"):
            self.assertEqual(collect(None, 16), [callback, display])

    def test_phase_guards(self):
        phases = probe["phases"]
        rows = [(0, "request", None), (2000000000, "create", 125),
                (3000000000, "display", 3001)]
        self.assertEqual(phases(rows), (1875, 125, 1000))
        for invalid in (rows[1:], rows + rows[:1], rows[:2] + [(2500000000, "display", 3600)],
                        rows[:1] + [(1000000, "create", 125)] + rows[-1:]):
            self.assertIsNone(phases(invalid))

    def test_callback(self):
        component = probe["LAUNCHER"][1]
        data = (struct.pack("<IBBBiBI", 30057, 3, 4, 0, 123, 2, len(component))
                + component + struct.pack("<BI", 2, 4) + b"test" + struct.pack("<Bq", 1, 122))
        self.assertEqual(events(probe["HEADER"].pack(10123, 22, 22, 4, 19, 5, len(data)) + data),
                         [(19000000005, "create", 122)])


if __name__ == "__main__":
    unittest.main()
