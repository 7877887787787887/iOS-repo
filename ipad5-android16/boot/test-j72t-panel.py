"""Host-only tests for the passive J72t timing reader."""
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import runpy
import shutil
import subprocess
import unittest


probe = runpy.run_path(str(Path(__file__).with_name("measure-j72t-panel.py")))
report, motion, frames = (probe[k] for k in ("report", "motion", "frames"))


def history(count=20):
    return ["---PROFILEDATA---", "Flags,FrameCompleted,IntendedVsync,"] + [
        f"0,{1000000000 + 20000000 * i + duration},{1000000000 + 20000000 * i},"
        for i, duration in enumerate([16000000, 19000000] * (count // 2))
    ] + ["0,0,100,", "1,200,100,", "0,9223372036854775807,100,", "---PROFILEDATA---"]


class Panel(unittest.TestCase):
    def test_history(self):
        self.assertEqual(frames(history()), ([16, 19] * 10, 3))
        for rows in (history()[:-1], history()[1:], ["---PROFILEDATA---", "Other,Column,"]):
            with self.assertRaises(ValueError):
                frames(rows)

    def test_overall(self):
        rows = ["J72t", "16666666"]
        for app in probe["APPS"]:
            rows.extend(["app " + app] + history())
        evidence = StringIO()
        with redirect_stdout(evidence):
            self.assertEqual(report("\n".join(rows), False), 0)
            self.assertEqual(report("\n".join(rows[:-len(history())]), False), 2)
            for index, value in ((0, "VM"), (1, "8333333"), (2, "app unknown")):
                bad = rows.copy()
                bad[index] = value
                with self.assertRaises(ValueError):
                    report("\n".join(bad), False)
        self.assertIn("median 17.50 ms, p95 19.00 ms 10 over one refresh period", evidence.getvalue())

    def test_motion(self):
        rows = [f"move 3.{i * 8000:06d}" for i in range(21)]
        self.assertEqual(motion(rows + ["move 4.000000"]), ([8] * 20, 1))
        for bad in (rows[:20], rows + ["dropped"], rows + rows[:1], rows + [rows[-1]]):
            with self.assertRaises(ValueError):
                motion(bad)

    @unittest.skipUnless(shutil.which("awk"), "Requires awk")
    def test_on_device_filter(self):
        awk = probe["TOUCH"].split(" | awk '", 1)[1].rsplit("'", 1)[0]
        raw = ("[      14.000003] 0003 0035 00000123\n"
               "[      14.000004] 0003 0036 00000456\n"
               "[      14.000005] 0000 0000 00000000\n"
               "[      14.000006] 0000 0000 00000000\n")
        p = subprocess.run(["awk", awk], input=raw, capture_output=True, text=True, check=True)
        self.assertEqual(p.stdout, "move 14.000005\n")
        p = subprocess.run(["awk", awk], input=raw.replace("0000 0000", "0000 0003", 1),
                           capture_output=True, text=True)
        self.assertEqual((p.returncode, p.stdout), (1, "dropped\n"))


if __name__ == "__main__":
    unittest.main()
