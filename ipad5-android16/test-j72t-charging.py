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
present: true
level: 61
status: 2"""


class Power(unittest.TestCase):
    def test_charge_must_rise(self):
        first = compare(BATTERY, LIGHTNING, ANDROID)
        last = compare(BATTERY.replace("4880000", "4883000"), LIGHTNING, ANDROID)
        self.assertTrue(increased([first, last]))
        self.assertFalse(increased([first, first]))
        self.assertFalse(increased([last, first]))
        self.assertFalse(increased([first, dict(last, current_uA=-1000)]))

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
