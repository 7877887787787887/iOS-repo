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


def supply_report(read, name):
    # Use the scalar nodes labeled sysfs_batteryinfo in the device policy.
    # The generic uevent file may be inaccessible to an enforcing ADB shell.
    attrs = {"battery": ("type", "present", "capacity", "current_now", "charge_now", "status"),
             "lightning": ("type", "online", "current_max", "usb_type")}[name]
    root = f"/sys/class/power_supply/{name}/"
    values = read("cat", *(root + key for key in attrs)).splitlines()
    if len(values) != len(attrs) or not all(v.strip() for v in values):
        raise ValueError(f"Incomplete {name} report")
    return "\n".join([f"POWER_SUPPLY_NAME={name}"] + [
        f"POWER_SUPPLY_{key.upper()}={value}" for key, value in zip(attrs, values)])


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
    if grant < 0:
        raise ValueError("Invalid Lightning current grant")
    expected = {"status": codes[status], "level": str(level), "Max charging current": str(grant),
                "Max charging voltage": "5000000" if grant > 0 else "0"}
    for name in ("AC", "USB", "Dock", "Wireless"):
        expected[name + " powered"] = str(name == source).lower()
    mismatch = [key for key, value in expected.items() if info.get(key) != value]
    try:
        counter = int(info["Charge counter"])
    except (KeyError, ValueError):
        counter = None
    if (counter is None or not 0 <= counter <= 2**31 - 1 or
            (counter == 0 and charge > 0 and level > 0)):
        mismatch.append("Charge counter")
    return dict(source=source, level=level, status=status, current_uA=current,
                charge_uAh=charge, android_charge_uAh=counter, grant_uA=grant, mismatches=mismatch)


def increased(samples):
    if len(samples) < 2 or any(
            row["mismatches"] or not row["source"] or row["status"] != "Charging"
            or row["current_uA"] <= 0 or row["grant_uA"] <= 0 for row in samples):
        return False
    # BatteryService can lag sysfs. Require rising counters with overlapping
    # ranges instead of requiring two asynchronous reads to match exactly.
    first, last = samples[0], samples[-1]
    start, end = first["charge_uAh"], last["charge_uAh"]
    android_start, android_end = first["android_charge_uAh"], last["android_charge_uAh"]
    return (end > start and android_end > android_start
            and max(start, android_start) <= min(end, android_end))


def check_board(read):
    if read("getprop", "ro.product.vendor.device") != "j72t-port":
        raise ValueError("Expected the J72t Android product")
    raw = read("cat", "/sys/firmware/devicetree/base/compatible")
    if "Permission denied" in raw:
        raise ValueError("Device tree access denied. Check the J72t userdebug board policy")
    if raw.split("\0")[:2] != ["apple,j72t", "apple,s8003"]:
        raise ValueError("Cannot verify J72t/S8003 from the device tree")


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
        check_board(read)
        row = compare(supply_report(read, "battery"), supply_report(read, "lightning"),
                      read("dumpsys", "battery"))
        rows.append(row)
        print(json.dumps(row), flush=True)
    counters = [row["android_charge_uAh"] for row in rows]
    print(json.dumps({"net_charging_confirmed": increased(rows),
                      "android_delta_uAh": None if None in counters else counters[-1] - counters[0],
                      "delta_uAh": rows[-1]["charge_uAh"] - rows[0]["charge_uAh"]}))
    return 0 if increased(rows) else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (KeyError, OSError, ValueError, subprocess.SubprocessError) as exc:
        raise SystemExit(f"Could not verify charging: {exc}")
