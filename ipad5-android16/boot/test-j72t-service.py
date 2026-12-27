"""Negative controls for the physical USB trial. All host transports are fixtures."""
import io
import runpy
import struct
import tempfile
from pathlib import Path
import unittest

here = Path(__file__).parent
client = runpy.run_path(str(here / "renew-j72t.py"))
audit = runpy.run_path(str(here / "audit-j72t-logs.py"))["audit"]
firmware = runpy.run_path(str(here / "verify-builtin-firmware.py"))
product = runpy.run_path(str(here / "service-images.py"))


class Trial(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.port = Path(work.name)
        (self.port / "idVendor").write_text("18d1")
        (self.port / "idProduct").write_text("4ee7")
        self.boot = "-".join("a" * n for n in (8, 4, 4, 4, 12))
        self.ops = []

    def query(self, stmt):
        self.ops.append(stmt)
        return self.boot if len(self.ops) == 1 else "419999"

    def test_live(self):
        self.assertEqual(client["renew"](self.port, None, self.query), self.boot)
        self.assertEqual(len(self.ops), 2)
        for check in ("j72t_return=420", "kexec/loaded", "userdebug", "CONFIGURED", "Enforcing",
                      "s8003", "j72t-port", "battery/capacity", self.boot):
            self.assertIn(check, self.ops[1])
        self.assertNotIn("echo renew", self.ops[0])

    def test_exact_cpu_timer(self):
        import subprocess
        for dual, mask, args in ((False, "0", "nr_cpus=1 j72t_return=420"),
                                 (True, "0-1", "nr_cpus=2 j72t_return=420-dual")):
            probe = client["cpu_probe"](dual)
            def matches(line, possible=mask, online=mask):
                script = """set -eu
cat() {
    case "$1" in
        */possible) echo "$possible" ;;
        */online) echo "$online" ;;
        /proc/cmdline) echo "$line" ;;
        *) exit 1 ;;
    esac
}
""" + probe
                return subprocess.run(["sh", "-c", script],
                                      env={"line": line, "possible": possible, "online": online}).returncode == 0
            self.assertTrue(matches("quiet " + args + " console=null"))
            for invalid in ("", args + "-extra", args + " " + args, args + " nr_cpus=1",
                            args + " j72t_return=420", args.split()[1], "nr_cpus=1 j72t_return=420-dual",
                            "nr_cpus=2 j72t_return=420"):
                self.assertFalse(matches(invalid), invalid)
            self.assertFalse(matches(args, online="1"))
            self.assertFalse(matches(args, possible="0-2"))

    def test_dual_renewal(self):
        self.assertEqual(client["renew"](self.port, None, self.query, dual=True), self.boot)
        for body in self.ops:
            self.assertIn("j72t_return=420-dual)", body)
            self.assertIn("nr_cpus=2)", body)
            self.assertIn("cpu/online", body)
            self.assertIn("kexec/loaded", body)
        self.assertNotIn("echo renew", self.ops[0])
        self.assertIn(self.boot, self.ops[1])

    def test_stale(self):
        with self.assertRaises(RuntimeError):
            client["renew"](self.port, "old", self.query)
        self.assertEqual(len(self.ops), 1)
        (self.port / "idProduct").write_text("1014")
        with self.assertRaises(RuntimeError):
            client["renew"](self.port, None, self.query)
        self.assertEqual(len(self.ops), 1)

    def test_invalid_timeout(self):
        for ms in ("", "300000", "-1", "420001", "ignored"):
            with self.assertRaises(RuntimeError):
                client["renew"](self.port, None, lambda stmt: ms if "echo renew" in stmt else self.boot)

    def test_offline(self):
        def disconnected(*args, **kwargs):
            raise ConnectionError("fixture")
        with self.assertRaises(ConnectionError):
            client["host"]("fixture", disconnected, self.fail)
        with self.assertRaises(ValueError):
            client["host"]("-o", disconnected)

    def test_one_device_hold(self):
        import subprocess
        (self.port / "devnum").write_text("52")
        waits = []
        def simulate(port, previous):
            self.assertEqual(previous, self.boot)
            if not waits:
                raise subprocess.TimeoutExpired("adb", 9)
            (port / "devnum").write_text("53")
            return previous
        with self.assertRaisesRegex(RuntimeError, "enumeration changed"):
            client["hold"](self.port, self.boot, simulate, waits.append)
        self.assertEqual(waits, [10, 60])
        with self.assertRaises(ValueError):
            client["hold"](self.port, "", self.fail, self.fail)
        with self.assertRaises(RuntimeError):
            client["hold"](self.port, self.boot, lambda *a: "other", self.fail)
        def reject(*args):
            raise RuntimeError("low battery")
        with self.assertRaisesRegex(RuntimeError, "low battery"):
            client["hold"](self.port, self.boot, reject, self.fail)

    def test_log_overlap(self):
        avc = "audit(0.0:12): avc: denied { read } for scontext=u:r:foo:s0 tcontext=u:object_r:bar:s0 tclass=file"
        first, second = (self.port / x for x in ("one", "two"))
        first.write_text(avc + "\n[sys.boot_completed]: [1]\n")
        second.write_text(avc + "\n" + avc.replace("0.0:", "33.2:") + "\nmonitoring sys.boot_completed=1")
        out = io.StringIO()
        summary, _ = audit([first, second], out)
        self.assertEqual(len(out.getvalue().splitlines()), 5)
        self.assertEqual(summary["counts"]["duplicate_lines"], 1)
        self.assertEqual(summary["denials"], {"foo -> bar:file read": 1})
        self.assertEqual(summary["flags"]["boot_completed_property"], 1)

    def test_linked_firmware(self):
        self.assertEqual(len(firmware["names"]()), 21)
        table = {"_text": 100, "__start_builtin_fw": 100, "__end_builtin_fw": 124}
        image = struct.pack("<QQQ", 124, 126, 2) + b"f\0ab"
        verify = firmware["verify"]
        verify({"f": b"ab"}, image, table)
        for bad in (image[:-1], image[:-1] + b"z", bytes(24), bytes(8) + image[8:]):
            with self.assertRaises(ValueError):
                verify({"f": b"ab"}, bad, table)

    def test_adbe_binding(self):
        binding = runpy.run_path(str(here / "bind-service.py"))
        delta = runpy.run_path(str(here / "stage-responsive.py"))
        tools = runpy.run_path(str(here / "prepare-return.py"))
        selector = runpy.run_path(str(here / "select-touch-trial.py"))
        self.assertEqual(selector["ENTRY"], "dev-j72t-android-" + tools["H4_TIMER"][:8])
        self.assertNotEqual(tools["H4_TIMER"], tools["SERVICE_TIMER"])
        with self.assertRaisesRegex(ValueError, "H4 requires service recovery"):
            tools["check_tools"](b"", b"", True, h4=True)
        self.assertNotEqual(tools["ADBE_INITRD"], tools["SERVICE_INITRD"])
        for name, hashes in delta["ADBE"].items():
            self.assertEqual(hashes, (binding["SERVICE"][name], binding["ADBE"][name]))
            self.assertNotEqual(*hashes)
        self.assertEqual(tools["checks"]["stage_name"](binding["ADBE"]), "j72t-android-stage-ef78dcf8")

    def test_adbe_inputs(self):
        adbe = runpy.run_path(str(here / "adbe-images.py"))
        image = self.port / "system.img"
        image.write_bytes(b"unrelated")
        for pin in (adbe["ENGINE"], adbe["ALLOC"]):
            with self.assertRaisesRegex(ValueError, "Unreviewed renderer"):
                adbe["replace"](b"old", image, pin, self.port)
        with self.assertRaisesRegex(ValueError, "disposable VM"):
            adbe["base"]["vm_bgra"](image, image)
        with self.assertRaisesRegex(ValueError, "Wrong J72t service pair"):
            adbe["create"](self.port, image, image, self.port / "out")
        self.assertFalse((self.port / "out").exists())
        self.assertEqual(image.read_bytes(), b"unrelated")

    def test_h4_vm_updates_are_private(self):
        image = self.port / "system.img"
        image.write_bytes(b"original")
        with self.assertRaisesRegex(ValueError, "disposable VM"):
            product["img"]["panel_properties"](image)
        stage = runpy.run_path(str(here / "staged-software-display.py"))
        with self.assertRaisesRegex(ValueError, "ADBE guest"):
            stage["prepare"](image, image, b"", adbe="no", panel_props=True)
        self.assertEqual(image.read_bytes(), b"original")

    def test_software_display(self):
        self.assertIn(b"service.sf.prime_shader_cache=0\n",
                      product["rendering"](b"debug.renderengine.backend=skiavkthreaded\n"))
        with self.assertRaises(ValueError):
            product["driver_prop"](b"ro.product.vendor.device=generic\nro.hardware.vulkan=j72s\n")
        with self.assertRaises(ValueError):
            product["rendering"](b"debug.renderengine.backend=skiaglthreaded\n")
        with self.assertRaises(ValueError):
            product["effects"](b"<effects/>")


if __name__ == "__main__":
    unittest.main()
