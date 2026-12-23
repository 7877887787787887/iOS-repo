#!/usr/bin/env python3
"""Read-only Android battery comparison for one explicitly selected J72t."""
import argparse
import json
import re
import subprocess
import time


def fields(text, delimiter):
    return {k.strip(): v.strip() for k, sep, v in
            (line.partition(delimiter) for line in text.splitlines()) if sep}


def compare(gauge, lightning, android):
    if "UPDATES STOPPED" in android:
        raise ValueError("BatteryService updates are frozen")
    b = fields(gauge, "=")
    usb = fields(lightning, "=")
    info = fields(android, ":")
    if (b["POWER_SUPPLY_NAME"], b["POWER_SUPPLY_TYPE"], usb["POWER_SUPPLY_NAME"],
            usb["POWER_SUPPLY_TYPE"]) != ("battery", "Battery", "lightning", "USB"):
        raise ValueError("Unexpected J72t power supplies")
    if b["POWER_SUPPLY_PRESENT"] != "1" or info["present"] != "true":
        raise ValueError("Battery not present in both reports")
    level = int(b["POWER_SUPPLY_CAPACITY"])
    current = int(b["POWER_SUPPLY_CURRENT_NOW"])
    charge = int(b["POWER_SUPPLY_CHARGE_NOW"])
    status = b["POWER_SUPPLY_STATUS"]
    codes = {"Charging": "2", "Discharging": "3", "Not charging": "4", "Full": "5"}
    if status not in codes or not 0 <= level <= 100 or charge < 0:
        raise ValueError("Invalid gauge data")
    online = {"0": False, "1": True}[usb["POWER_SUPPLY_ONLINE"]]
    source = None
    if online:
        active = re.findall(r"\[([^\]]+)\]", usb["POWER_SUPPLY_USB_TYPE"])
        if len(active) != 1:
            raise ValueError("Cannot identify active Lightning source")
        source = {"DCP": "AC", "BrickID": "AC", "ACA": "Dock"}.get(active[0], "USB")
    grant = int(usb["POWER_SUPPLY_CURRENT_MAX"]) if online else 0
    expected = {"status": codes[status], "level": str(level), "Max charging current": str(grant)}
    for name in ("AC", "USB", "Dock", "Wireless"):
        expected[name + " powered"] = str(name == source).lower()
    mismatch = [key for key, value in expected.items() if info.get(key) != value]
    return dict(source=source, level=level, status=status, current_uA=current,
                charge_uAh=charge, grant_uA=grant, mismatches=mismatch)


def increased(samples):
    return (len(samples) >= 2 and all(
        not row["mismatches"] and row["source"] and row["status"] == "Charging"
        and row["current_uA"] > 0 for row in samples)
        and samples[-1]["charge_uAh"] > samples[0]["charge_uAh"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serial", required=True, help="Authorized Android ADB serial")
    parser.add_argument("--samples", type=int, default=4)
    parser.add_argument("--interval", type=int, default=30, help="Seconds between samples")
    args = parser.parse_args()
    if args.samples < 2 or args.interval < 1:
        parser.error("Use at least two samples and a positive interval")

    def read(*command):
        return subprocess.check_output(["adb", "-s", args.serial, "exec-out", *command],
                                       timeout=20).decode().strip()

    rows = []
    for i in range(args.samples):
        if i:
            time.sleep(args.interval)
        if read("getprop", "ro.product.vendor.device") != "j72t-port":
            raise ValueError("Expected the J72t Android product")
        board = read("cat", "/sys/firmware/devicetree/base/compatible").split("\0")
        if board[:2] != ["apple,j72t", "apple,s8003"]:
            raise ValueError("Cannot verify J72t/S8003 from the device tree")
        root = "/sys/class/power_supply/"
        row = compare(read("cat", root + "battery/uevent"), read("cat", root + "lightning/uevent"),
                      read("dumpsys", "battery"))
        rows.append(row)
        print(json.dumps(row), flush=True)
    print(json.dumps({"net_charging_confirmed": increased(rows),
                      "delta_uAh": rows[-1]["charge_uAh"] - rows[0]["charge_uAh"]}))
    return 0 if increased(rows) else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Could not verify charging: {exc}")
