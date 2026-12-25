"""Synthetic Linux and Android reports. No device or ADB dependency."""
from pathlib import Path
import runpy
import unittest

script = runpy.run_path(str(Path(__file__).with_name("check-j72t-charging.py")))
compare, increased = script["compare"], script["increased"]
BATTERY = """POWER_SUPPLY_NAME=battery
POWER_SUPPLY_TYPE=Battery
POWER_SUPPLY_PRESENT=1
POWER_SUPPLY_STATUS=Charging
POWER_SUPPLY_CAPACITY=61
POWER_SUPPLY_CURRENT_NOW=310000
POWER_SUPPLY_CHARGE_NOW=4880000"""
LIGHTNING = """POWER_SUPPLY_NAME=lightning
POWER_SUPPLY_TYPE=USB
POWER_SUPPLY_ONLINE=1
POWER_SUPPLY_CURRENT_MAX=2100000
POWER_SUPPLY_USB_TYPE=Unknown SDP DCP CDP ACA C [BrickID]"""
ANDROID = """AC powered: true
USB powered: false
Dock powered: false
Wireless powered: false
Max charging current: 2100000
Max charging voltage: 5000000
Charge counter: 4880000
present: true
level: 61
status: 2"""


class Power(unittest.TestCase):
    def test_board_policy_is_scoped_to_read_only_identity(self):
        policy = Path(__file__).parent / "j72t-ui-product/android-hal/power/sepolicy"
        label = "vendor_sysfs_j72t_compatible"
        self.assertEqual((policy / "genfs_contexts").read_text().split(), [
            "genfscon", "sysfs", "/firmware/devicetree/base/compatible",
            f"u:object_r:{label}:s0"])
        rules = (policy / "board_identity.te").read_text()
        self.assertIn(f"userdebug_or_eng(`\n    allow shell {label}:file {{ getattr open read }};\n')",
                      rules)

    def test_board_identity_is_required_even_with_matching_product(self):
        def verify(identity, product="j72t-port"):
            def read(command, arg):
                return {("getprop", "ro.product.vendor.device"): product,
                        ("cat", "/sys/firmware/devicetree/base/compatible"): identity}[command, arg]
            script["check_board"](read)

        board = "apple,j72t\0apple,s8003\0"
        verify(board)
        with self.assertRaisesRegex(ValueError, "Expected the J72t"):
            verify(board, product="other")
        with self.assertRaisesRegex(ValueError, "access denied"):
            verify("cat: compatible: Permission denied")
        for other in ("", "linux,dummy-virt\0", "apple,j72s\0apple,s8000\0",
                      "apple,j72t\0apple,s8000\0", "apple,j72t\0"):
            with self.subTest(identity=other), self.assertRaisesRegex(ValueError, "Cannot verify"):
                verify(other)

    def test_scalar_reports(self):
        def read(command, *paths):
            self.assertEqual(command, "cat")
            values = []
            for path in paths:
                _, name, key = path.rsplit("/", 2)
                text = {"battery": BATTERY, "lightning": LIGHTNING}[name]
                values.append(script["fields"](text, "=")["POWER_SUPPLY_" + key.upper()])
            return "\n".join(values)

        supply = script["supply_report"]
        self.assertEqual(compare(supply(read, "battery"), supply(read, "lightning"), ANDROID),
                         compare(BATTERY, LIGHTNING, ANDROID))
        with self.assertRaises(ValueError):
            supply(lambda *args: "Battery\n1", "battery")

    def test_charge_must_rise(self):
        first = compare(BATTERY, LIGHTNING, ANDROID)
        last = compare(BATTERY.replace("4880000", "4883000"), LIGHTNING,
                       ANDROID.replace("4880000", "4882000"))
        self.assertTrue(increased([first, last]))
        self.assertFalse(increased([first, first]))
        self.assertFalse(increased([last, first]))
        self.assertFalse(increased([first, dict(last, current_uA=-1000)]))
        self.assertFalse(increased([first, dict(last, grant_uA=0)]))
        self.assertFalse(increased([first, dict(last, android_charge_uAh=4880000)]))
        self.assertFalse(increased([dict(first, android_charge_uAh=10),
                                    dict(last, android_charge_uAh=20)]))

    def test_framework_counter_and_voltage(self):
        first = compare(BATTERY, LIGHTNING, ANDROID)
        for before, after, field in (
                ("5000000", "0", "Max charging voltage"),
                ("Charge counter: 4880000", "", "Charge counter"),
                ("4880000", "0", "Charge counter"),
                ("4880000", "unknown", "Charge counter"),
                ("4880000", "-1", "Charge counter")):
            with self.subTest(after=after, field=field):
                last = compare(BATTERY.replace("4880000", "4883000"), LIGHTNING,
                               ANDROID.replace(before, after))
                self.assertIn(field, last["mismatches"])
                self.assertFalse(increased([first, last]))

    def test_usb_can_discharge(self):
        sample = compare(BATTERY.replace("Charging", "Discharging").replace("310000", "-187000"),
                         LIGHTNING.replace("[BrickID]", "[SDP]").replace("2100000", "500000"),
                         ANDROID.replace("AC powered: true", "AC powered: false")
                         .replace("USB powered: false", "USB powered: true")
                         .replace("2100000", "500000").replace("status: 2", "status: 3"))
        self.assertEqual(sample["mismatches"], [])
        self.assertFalse(increased([sample, dict(sample, charge_uAh=4881000)]))

    def test_framework_mismatch(self):
        row = compare(BATTERY, LIGHTNING, ANDROID.replace("status: 2", "status: 3"))
        self.assertEqual(row["mismatches"], ["status"])
        self.assertFalse(increased([row, dict(row, charge_uAh=4881000)]))

    def test_unreadable_or_frozen(self):
        for battery, usb, framework in (
                (BATTERY, LIGHTNING, ANDROID + "\n(UPDATES STOPPED)"),
                (BATTERY, LIGHTNING.replace("[BrickID]", "BrickID"), ANDROID),
                (BATTERY.replace("PRESENT=1", "PRESENT=0"), LIGHTNING, ANDROID)):
            with self.assertRaises(ValueError):
                compare(battery, usb, framework)


if __name__ == "__main__":
    unittest.main()
