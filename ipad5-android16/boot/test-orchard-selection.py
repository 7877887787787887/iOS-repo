"""Test Orchard probe selection before any privileged operation."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

RUNNER = Path(__file__).with_name("test-orchard-allocator.sh")


class OrchardSelection(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        self.probe = root / "probe"
        self.probe.write_bytes(b"fixture")
        self.calls = root / "calls"
        sudo = root / "sudo"
        sudo.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > "$J72T_TEST_CALLS"\nexit 42\n')
        sudo.chmod(0o755)
        self.env = os.environ.copy()
        self.env["PATH"] = str(root) + os.pathsep + self.env["PATH"]
        self.env["J72T_TEST_CALLS"] = str(self.calls)

    def run_probe(self, mode, vendor):
        self.env["J72T_TEST_VENDOR"] = vendor
        return subprocess.run(
            ["bash", str(RUNNER), mode, str(self.probe)],
            env=self.env, capture_output=True, text=True, check=False
        )

    def test_tablet_pair_passed_to_isolated_runner(self):
        run = self.run_probe("--adbe-buffers", "staged-tablet321")
        self.assertEqual(run.returncode, 42)
        args = self.calls.read_text().splitlines()
        self.assertEqual(args[-3:], [str(self.probe), "adbe", "staged-tablet321"])
        self.assertIn("--mount", args)
        self.assertIn("--net", args)
        self.assertIn("--pid", args)

    def test_wrong_probe_refused_before_privilege(self):
        run = self.run_probe("--gralloc-ipc", "staged-tablet321")
        self.assertNotEqual(run.returncode, 0)
        self.assertFalse(self.calls.exists())

    def test_adbe_requires_supported_selection(self):
        run = self.run_probe("--adbe-buffers", "unknown")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("staged-tablet321", run.stderr)
        self.assertFalse(self.calls.exists())

    def test_existing_adbe_pair_remains_available(self):
        run = self.run_probe("--adbe-buffers", "staged-adbe")
        self.assertEqual(run.returncode, 42)
        self.assertEqual(self.calls.read_text().splitlines()[-1], "staged-adbe")


if __name__ == "__main__":
    unittest.main()
