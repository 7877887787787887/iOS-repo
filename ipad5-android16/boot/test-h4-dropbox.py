"""Require the root cause, readiness warning, startup and later reporting."""
from pathlib import Path
import runpy
import unittest

module = runpy.run_path(str(Path(__file__).with_name("audit-h4-dropbox.py")))
cpu, activity, timing, registry, service = module["TAGS"]


def fixture():
    return {
        cpu: [(1000, 838, 1, 6, b"Failed to initialize CPU info reader.")],
        activity: [(1000, 838, 2, 5, b"J72VM DropBox pending publication")],
        timing: [(1000, 838, 3, 3, b"StartDropBoxManager"),
                 (1000, 838, 4, 2, b"StartDropBoxManager took to complete: 1ms")],
        registry: [],
        service: [(1000, 838, 5, 4, b"add tag=system_server_strictmode isTagEnabled=true flags=0x2")],
    }


class DropBoxTests(unittest.TestCase):
    def test_requires_warning_and_later_submission(self):
        result = module["check"](838, fixture())
        self.assertEqual(result["early_skips"], 1)
        self.assertEqual(result["later_submissions"], 1)
        for tag in (cpu, activity, timing, service):
            rows = fixture()
            rows[tag].pop()
            with self.assertRaises(ValueError):
                module["check"](838, rows)

    def test_wrong_server_or_sequence(self):
        for tag, replacement in (
            (registry, (1000, 838, 6, 6, b"No service published for: dropbox")),
            (activity, (1000, 838, 6, 5, b"J72VM DropBox pending publication")),
            (service, (1000, 838, 2, 4, fixture()[service][0][-1])),
            (service, (1000, 837, 5, 4, fixture()[service][0][-1])),
        ):
            rows = fixture()
            rows[tag] = [replacement]
            with self.assertRaises(ValueError):
                module["check"](838, rows)


if __name__ == "__main__":
    unittest.main()
