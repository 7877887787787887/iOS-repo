#!/usr/bin/env python3
"""Observe a single Pi USB port before and after a J72t trial. No device writes."""
import argparse
import re
import subprocess
import time
from pathlib import Path

PROPS = ("ro.product.vendor.device", "ro.board.platform", "ro.build.version.sdk",
         "init.svc.zygote", "init.svc.surfaceflinger", "init.svc.bootanim",
         "sys.boot_completed")
QUERY = "; ".join("getprop " + p for p in PROPS) + (
    "; getenforce; pidof com.android.systemui || echo absent"
    "; pidof com.android.launcher3 || echo absent")
# The displays subcommand omits mTopFocusedDisplayId.
FOCUS = ("dumpsys window | grep -E "
         "'^[[:space:]]*(Display: mDisplayId=|mCurrentFocus=|mTopFocusedDisplayId=)'")


def launcher_focused(dump):
    """Interpret the Android 16 window dump without printing any window titles."""
    primary = False
    top = []
    focus = []
    for line in dump.splitlines():
        line = line.strip()
        if line.startswith("mTopFocusedDisplayId="):
            top.append(line.removeprefix("mTopFocusedDisplayId="))
        elif line.startswith("Display: mDisplayId="):
            primary = line.split()[1] == "mDisplayId=0"
        elif primary and line.startswith("mCurrentFocus="):
            focus.append(line)
    if len(top) != 1 or len(focus) != 1:
        return "unknown"
    home = re.fullmatch(
        r"mCurrentFocus=Window\{[0-9a-fA-F]+ u[0-9]+ com\.android\.launcher3/"
        r"(?:com\.android\.launcher3)?\.uioverrides\.QuickstepLauncher\}", focus[0])
    return "yes" if top == ["0"] and home else "no"


def adb(*args):
    return subprocess.run(["adb", *args], check=True, timeout=6, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def probe(port, root=Path("/sys/bus/usb/devices"), run=adb):
    node = root / port
    try:
        vid = (node / "idVendor").read_text().strip()
        pid = (node / "idProduct").read_text().strip()
        product = (node / "product").read_text().strip() if (node / "product").exists() else ""
    except FileNotFoundError:
        return "USB absent"
    if vid == "05ac":
        return {"1227": "DFU", "1281": "Recovery", "1014": "Omarchy" if product == "Omarchy"
                else "Apple USB"}.get(pid, "Apple USB")
    if (vid, pid, product) != ("18d1", "4ee7", "iPad 5 Android"):
        return "Other USB device"
    rows = [line.split() for line in run("devices", "-l").splitlines()
            if "usb:" + port in line.split()]
    if len(rows) != 1 or len(rows[0]) < 2:
        return "Android USB present, waiting for ADB transport"
    row = rows[0]
    if row[1] != "device":
        return "Android ADB " + row[1]
    ids = [x.split(":")[1] for x in row if re.fullmatch(r"transport_id:[0-9]+", x)]
    if len(ids) != 1:
        return "ADB transport ID unavailable"
    lines = run("-t", ids[0], "shell", QUERY).splitlines()
    if len(lines) != 10 or lines[:3] != ["j72t-port", "s8003", "36"]:
        return "Unconfirmed Android identity or incomplete properties"
    ui, launcher = (bool(re.fullmatch(r"[1-9][0-9]*( [1-9][0-9]*)*", p)) for p in lines[8:])
    ready = lines[3:7] == ["running", "running", "stopped", "1"] and ui
    focus = "unknown"
    if ready and launcher:
        try:
            focus = launcher_focused(run("-t", ids[0], "shell", FOCUS))
        except (OSError, subprocess.SubprocessError):
            pass  # The transport may disappear while collecting the optional window dump.
    return ("Android boot completed" if ready else "Android starting") + (
        f" | zygote={lines[3]} surfaceflinger={lines[4]} bootanim={lines[5]}"
        f" completed={lines[6]} SELinux={lines[7]} SystemUI={ui}"
        f" Launcher3={launcher} HomeFocused={focus}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="Pi USB topology, for example 3-1")
    parser.add_argument("--seconds", type=int, default=0, help="default is one sample")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+-[0-9]+(?:\.[0-9]+)*", args.port) or args.seconds < 0:
        parser.error("invalid USB port or duration")
    end = time.monotonic() + args.seconds
    last = None
    while True:
        try:
            status = probe(args.port)
        except (OSError, subprocess.SubprocessError) as exc:
            status = "Probe unavailable " + type(exc).__name__
        if status != last:
            print(time.strftime("%FT%T%z"), status, flush=True)
            last = status
        if time.monotonic() >= end:
            break
        time.sleep(2)
