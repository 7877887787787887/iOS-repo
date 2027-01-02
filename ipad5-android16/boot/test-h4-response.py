import json
import runpy
import unittest
from pathlib import Path

report = runpy.run_path(str(Path(__file__).with_name("report-h4-response.py")))


class Response(unittest.TestCase):
    def test_feedback_is_tied_to_the_matching_app_and_sequence(self):
        tour = dict(events=[["Clock", [[.2, 1, 1]], .24], ["Home", [[1, 1, 1]], 1.1]],
                    frames=[(.19, 30), (.21, 32), (.24, 34), (1.1, 36)])
        measure = report["icon"]
        good = dict(seq=34, contact_to_preview_ms=40)
        self.assertEqual(measure(tour, "Clock", good), 40)
        for change in (dict(seq=36), dict(seq=32), dict(contact_to_preview_ms=45)):
            with self.assertRaises(ValueError):
                measure(tour, "Clock", good | change)
        del tour["frames"][1]
        with self.assertRaisesRegex(ValueError, "Missing sample"):
            measure(tour, "Clock", good)

    def test_timing_alone_cannot_become_a_pass(self):
        seconds = dict(boot_s=19, home_s=26, focus_s=27, drawer_s=28)
        early = "VM boot timing " + json.dumps(seconds)
        passed = "PASS standard KVM tour " + json.dumps(seconds)
        check = report["history"]
        self.assertFalse(check([early, "ValueError"])["combined_pass"])
        self.assertTrue(check([early, passed])["combined_pass"])
        for lines in ([early, early], [early, passed, passed], [early, passed, "failure"],
                      [early, passed.replace("28", "29")], [early.replace("28", "20")]):
            with self.assertRaises(ValueError):
                check(lines)

    def test_saved_summaries_do_not_mix_or_impute(self):
        for trial in ("711", "712"):
            path = Path(__file__).with_name("h4-response"+trial+".json")
            doc = json.loads(path.read_text())
            rows = doc["records"]
            self.assertEqual(report["summary"](rows), doc["summary"])
            self.assertEqual(report["summary"]([r for r in rows if r["combined_pass"]]),
                             doc["passed_only"])
            with self.assertRaisesRegex(ValueError, "duplicate"):
                report["summary"](rows + rows[:1])
            if trial == "711":
                self.assertEqual(doc["summary"]["layout_ms"]["Files"]["n"], 1)
                self.assertEqual(doc["summary"]["icon_ms"]["Files"]["n"], 2)
            else:
                self.assertEqual(doc["passed_only"]["runs"], 1)
                self.assertEqual(doc["summary"]["swipes_over_25ms"], 7)


if __name__ == "__main__":
    unittest.main()
