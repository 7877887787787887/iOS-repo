#!/usr/bin/env python3
"""Observe a single Pi USB port before and after a J72t trial. No device writes."""
import argparse
import os
import re
import stat
import subprocess
import time
from pathlib import Path

EARLY_USB = ("1d6b", "0104", "J72t boot diagnostics")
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
    primary_count = 0
    top = []
    focus = []
    for line in dump.splitlines():
        line = line.strip()
        if line.startswith("mTopFocusedDisplayId="):
            top.append(line.removeprefix("mTopFocusedDisplayId="))
        elif line.startswith("Display: mDisplayId="):
            primary = line.split()[1] == "mDisplayId=0"
            primary_count += int(primary)
        elif primary and line.startswith("mCurrentFocus="):
            focus.append(line)
    if primary_count != 1 or len(top) != 1 or len(focus) != 1:
        return "unknown"
    home = re.fullmatch(
        r"mCurrentFocus=Window\{[0-9a-fA-F]+ u[0-9]+ com\.android\.launcher3/"
        r"(?:com\.android\.launcher3)?\.uioverrides\.QuickstepLauncher\}", focus[0])
    return "yes" if top == ["0"] and home else "no"


def adb(*args):
    return subprocess.run(["adb", *args], check=True, timeout=6, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def usb_identity(node):
    try:
        # The same port path is reused across Android and Orchard boots.
        number = (node / "devnum").read_text().strip()
        vid = (node / "idVendor").read_text().strip()
        pid = (node / "idProduct").read_text().strip()
        product_file = node / "product"
        product = (product_file.read_bytes().removesuffix(b"\n").decode("ascii", errors="replace")
                   if product_file.exists() else "")
    except FileNotFoundError:
        return None
    return number, vid, pid, product


def diagnostic_tty(node, dev):
    # Only follow an ACM interface belonging to this exact USB port. Refuse
    # ambiguous interfaces, symlinks and stale /dev entries after replug.
    matches = [p for p in node.glob(node.name + ":*/tty/ttyACM*")
               if re.fullmatch(r"ttyACM[0-9]+", p.name)]
    if len(matches) != 1:
        return None
    tty = matches[0]
    number = (tty / "dev").read_text().strip()
    path = dev / tty.name
    info = path.lstat()
    if not stat.S_ISCHR(info.st_mode) or number != f"{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}":
        return None
    return path, info.st_rdev, info.st_ino


class EarlyReader:
    """Read only framed stage names from a single diagnostic enumeration."""

    def __init__(self, dev=Path("/dev")):
        self.dev = dev
        self.fd = self.key = self.attrs = None
        self.pending = b""

    def close(self):
        if self.fd is not None:
            if self.attrs is not None:
                import termios
                try:
                    termios.tcsetattr(self.fd, termios.TCSANOW, self.attrs)
                except (OSError, termios.error):
                    pass  # USB disconnected.
            os.close(self.fd)
        self.fd = self.key = self.attrs = None
        self.pending = b""

    def attach(self, tty):
        import termios
        path, device, inode = tty
        self.fd = os.open(path, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK | os.O_NOFOLLOW)
        info = os.fstat(self.fd)
        if not stat.S_ISCHR(info.st_mode) or (info.st_rdev, info.st_ino) != (device, inode):
            raise OSError("ACM device changed")
        try:
            # Disable the host's automatic echo and line editing. Preserve
            # baud rate and modem settings. Never send a command or payload.
            self.attrs = termios.tcgetattr(self.fd)
            local = self.attrs.copy()
            local[0] = 0
            local[3] = 0
            termios.tcsetattr(self.fd, termios.TCSANOW, local)
        except termios.error as exc:
            raise OSError("Cannot configure diagnostic input") from exc

    def feed(self, data):
        lines = (self.pending + data).split(b"\n")
        # Keep a bounded prefix, including one overflow byte. A suffix of
        # an oversized line must never become a separate valid marker.
        self.pending = lines.pop()[:47]
        return [m[1].decode("ascii") for line in lines
                if (m := re.fullmatch(rb"J72T ([a-z-]{1,40})\r?", line))]

    def poll(self, node, identity):
        if identity is None or identity[1:] != EARLY_USB:
            self.close()
            return None, []
        try:
            tty = diagnostic_tty(node, self.dev)
            if tty is None:
                self.close()
                return "Early USB waiting for ACM", []
            if self.key != (identity, tty):
                self.close()
                self.attach(tty)
                self.key = (identity, tty)
            try:
                data = os.read(self.fd, 4096)
            except BlockingIOError:
                return "Early USB connected", []
            if not data or usb_identity(node) != identity or diagnostic_tty(node, self.dev) != tty:
                self.close()
                return "Early USB changed", []
            return "Early USB connected", self.feed(data)
        except OSError as exc:
            self.close()
            return "Early USB unavailable " + type(exc).__name__, []


def probe(port, root=Path("/sys/bus/usb/devices"), run=adb):
    node = root / port
    before = usb_identity(node)
    if before is None:
        return "USB absent"
    _, vid, pid, product = before
    if (vid, pid) == ("1209", "316d") and re.fullmatch(r"m1n1 uartproxy(?: [ -~]+)?", product):
        return "m1n1 USB proxy descriptor (board unverified)"
    if vid == "05ac":
        return {"1227": "DFU", "1281": "Recovery", "1014": "Omarchy" if product == "Omarchy"
                else "Apple USB"}.get(pid, "Apple USB")
    if (vid, pid, product) != ("18d1", "4ee7", "iPad 5 Android"):
        return "Other USB device"
    # ADB can take several seconds. Do not attribute stale properties or
    # a foreground launcher to a new enumeration on the same USB port.
    try:
        result = android_status(port, run)
    except (OSError, subprocess.SubprocessError) as exc:
        result = "Android USB present, ADB unavailable " + type(exc).__name__
    after = usb_identity(node)
    if after is None:
        return "USB absent"
    if after != before:
        return "USB changed during Android probe"
    return result


def android_status(port, run):
    rows = [line.split() for line in run("devices", "-l").splitlines()
            if "usb:" + port in line.split()]
    if len(rows) != 1 or len(rows[0]) < 2:
        return "Android USB present, waiting for ADB transport"
    row = rows[0]
    # ADB prints this multi-word placeholder when the gadget omits a serial.
    # Match the physical port and transport id, never a guessed serial number.
    if row[:3] == ["(no", "serial", "number)"]:
        row = ["unknown", *row[3:]]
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
    # sys.boot_completed survives a SurfaceFlinger/zygote restart. Focus
    # corroborates launcher state but cannot prove a frame reached the panel.
    stage = ("Android Launcher3 focused" if focus == "yes" else
             "Android framework up, home unconfirmed" if ready else "Android starting")
    return stage + (
        f" | zygote={lines[3]} surfaceflinger={lines[4]} bootanim={lines[5]}"
        f" completed={lines[6]} SELinux={lines[7]} SystemUI={ui}"
        f" Launcher3={launcher} HomeFocused={focus}")


class RecoveryWatch:
    """Explain markers without treating USB enumeration as a successful boot."""
    def __init__(self):
        self.ram_hold = None
        self.failure = None
        self.returning = False
        self.unavailable = False

    def update(self, status, stages):
        for stage in stages:
            if stage == "ram-checking":
                self.__init__()
            elif stage.startswith("ram-hold-") and stage != self.ram_hold:
                self.ram_hold = stage
                reason = stage.removeprefix("ram-hold-")
                if reason == "sampled":
                    yield "Storage snapshot passed. Android kernel released. No transfer attempted."
                elif reason == "absent":
                    yield "Storage preflight found no matching controller or incomplete namespaces. Android kernel released."
                elif reason == "complete":
                    yield "RAM check passed. Android kernel loaded and released. Waiting in RAM."
                else:
                    yield "RAM check stopped at " + reason + ". Android has not started."
            elif stage == "recovery-check":
                self.__init__()
            elif stage.startswith("failed-") and stage != self.failure:
                self.failure = stage
                yield "Android stopped during " + stage[7:]
            elif stage == "return-orchard" and not self.returning:
                self.returning = True
                yield "Orchard return requested. Waiting for Linux USB."
            elif stage == "recovery-unavailable" and not self.unavailable:
                self.unavailable = True
                yield "Linux return unavailable. USB diagnostics only. Manual recovery may be needed."
        if status == "Omarchy" and (self.failure or self.returning):
            self.__init__()
            yield "Omarchy USB detected after the trial. Verify Linux over SSH."


def watch(port, seconds, early=False, root=Path("/sys/bus/usb/devices")):
    reader = EarlyReader() if early else None
    recovery = RecoveryWatch()
    end = time.monotonic() + seconds
    last = last_identity = None
    next_probe = 0
    try:
        while True:
            stages = []
            try:
                status = None
                if reader:
                    identity = usb_identity(root / port)
                    status, stages = reader.poll(root / port, identity)
                    if identity != last_identity:
                        next_probe = 0
                    last_identity = identity
                # Keep normal ADB traffic at the existing two-second cadence.
                if status is None and time.monotonic() >= next_probe:
                    status = probe(port, root)
                    next_probe = time.monotonic() + 2
            except (OSError, subprocess.SubprocessError) as exc:
                status = "Probe unavailable " + type(exc).__name__
                if reader:
                    reader.close()
            if status is not None and status != last:
                print(time.strftime("%FT%T%z"), status, flush=True)
                last = status
            for stage in stages:
                print(time.strftime("%FT%T%z"), "J72T", stage, flush=True)
            for message in recovery.update(status, stages):
                print(time.strftime("%FT%T%z"), message, flush=True)
            if time.monotonic() >= end:
                break
            time.sleep(0.2 if early else 2)
    finally:
        if reader:
            reader.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("port", help="Pi USB topology, for example 3-1")
    parser.add_argument("--seconds", type=int, default=0, help="default is one sample")
    parser.add_argument("--early", action="store_true", help="read J72t diagnostic ACM markers every 0.2s")
    args = parser.parse_args()
    if not re.fullmatch(r"[0-9]+-[0-9]+(?:\.[0-9]+)*", args.port) or args.seconds < 0:
        parser.error("invalid USB port or duration")
    watch(args.port, args.seconds, args.early)
