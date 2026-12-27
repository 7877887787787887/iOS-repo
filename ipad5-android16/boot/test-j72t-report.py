import runpy
import unittest
from pathlib import Path

module = runpy.run_path(str(Path(__file__).with_name("report-j72t-vm.py")))
evaluate = module["evaluate"]
header = "Private guest: test\n" + module["PROFILE"] + "\n"
events = "".join(f"{i}.0s observed {name}\n" for i, name in enumerate(module["REQUIRED"][:-1]))
home = "29.9s observed Launcher3 activity displayed via logd\n"


class BootReport(unittest.TestCase):
    def test_deadline(self):
        self.assertEqual(evaluate(header + events + home)[1], 0)
        self.assertEqual(evaluate(header + events + home.replace("29.9", "30.0"))[1], 1)

    def test_launcher_process_is_insufficient(self):
        self.assertEqual(evaluate(header + events + "19.0s observed Launcher3 process via logd")[1], 2)

    def test_no_combining_runs(self):
        with self.assertRaises(ValueError):
            evaluate(header + events + header + home)
        with self.assertRaises(ValueError):
            evaluate(header + events + "0.1s observed Launcher3 activity displayed")

    def test_completed_preview_requires_native_audit(self):
        run = header + "VM primary plane preview enabled\n" + events + home
        self.assertEqual(evaluate(run)[1], 2)
        complete = run + "VM native signal scan finished\n"
        self.assertEqual(evaluate(complete)[1], 0)
        for event in ("system_server fatal signal", "Bluetooth fatal signal", "native process fatal signal"):
            self.assertEqual(evaluate(complete + f"31.2s observed {event} via logd")[1], 1)
        self.assertIn("29.999s", evaluate(complete.replace("29.9", "29.999"))[0])

    def test_fault(self):
        self.assertEqual(evaluate(header + events + home + "30.0s observed Zygote termination")[1], 1)


if __name__ == "__main__":
    unittest.main()
