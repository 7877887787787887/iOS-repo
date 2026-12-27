"""Keep one verified Android USB session alive. No automatic reboot or boot selection."""
import argparse
from pathlib import Path
import re
import subprocess
import time

# Limit renewal to the debug image on the same J72t boot. A disconnected
# cable, SELinux mismatch or insufficient battery prevents the next write.
PROBE = r'''set -eu
test "$(id -u)" = 0
test "$(getprop ro.product.vendor.device)" = j72t-port
test "$(getprop ro.board.platform)" = s8003
test "$(getprop ro.hardware)" = j72t
test "$(getprop ro.build.type)" = userdebug
test "$(getprop ro.build.version.sdk)" = 36
test "$(getprop ro.hardware.vulkan)" = pastel
test "$(getenforce)" = Enforcing
test "$(cat /sys/class/android_usb/android0/state)" = CONFIGURED
test "$(cat /sys/kernel/kexec/loaded)" = 1
test "$(cat /sys/class/power_supply/battery/capacity)" -gt 30
test "$(cat /sys/devices/system/cpu/possible)" = 0
grep -qw 'j72t_return=420' /proc/cmdline
test -e /sys/kernel/j72t_renew
'''
READ = PROBE + 'cat /proc/sys/kernel/random/boot_id\n'
WRITE = PROBE + '''test "$(cat /proc/sys/kernel/random/boot_id)" = "{boot}"
echo renew > /sys/kernel/j72t_renew
cat /sys/kernel/j72t_renew
'''


def adb(body):
    p = subprocess.run(["adb", "-d", "shell", body], stdin=subprocess.DEVNULL,
                       capture_output=True, text=True, timeout=9)
    if p.returncode:
        raise RuntimeError("Debug connection or device prerequisites unavailable")
    return p.stdout.strip()


def renew(port, previous=None, query=adb):
    if (port / "idVendor").read_text().strip() != "18d1" or (port / "idProduct").read_text().strip() != "4ee7":
        raise RuntimeError("Expected Android USB on Pi port 3-1")
    boot = query(READ)
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot) or (previous and boot != previous):
        raise RuntimeError("Expired Android session")
    ms = query(WRITE.format(boot=boot))
    if not ms.isdecimal() or not 400000 <= int(ms) <= 420000:
        raise RuntimeError("Failed to verify the seven-minute deadline")
    return boot


def hold(port, boot, request=renew, sleep=time.sleep):
    """Optional Pi-side foreground monitor for one explicitly selected live session."""
    if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot):
        raise ValueError("One existing Android boot ID required")
    # Pin this enumeration as well as the Android boot ID. Never follow the
    # cable onto another device. A slow compositor can briefly stall adbd.
    dev = (port / "devnum").read_text().strip()
    if not dev.isdecimal():
        raise ValueError("Unknown USB device")
    failures = 0
    while (port / "devnum").read_text().strip() == dev:
        try:
            if request(port, boot) != boot:
                raise RuntimeError("Changed Android session")
        except subprocess.TimeoutExpired:
            failures += 1
            if failures >= 4:
                raise
            sleep(10)
            continue
        failures = 0
        print("Confirmed live Android over USB. Timer renewed for seven minutes.", flush=True)
        sleep(60)
    raise RuntimeError("USB enumeration changed")


def host(client, host_query=subprocess.run, sleep=time.sleep):
    if not re.fullmatch(r"(?:[A-Za-z0-9_]+@)?[A-Za-z0-9][A-Za-z0-9_.-]*", client):
        raise ValueError("Specify one SSH host")
    # Only a desktop-side loop can request another extension. Each SSH
    # command ends immediately and cannot keep renewing after disconnect.
    previous = None
    while True:
        args = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", client,
                "python3", "-I", "-B", "/run/j72t-service/renew-j72t.py", "--once"]
        if previous:
            args.append(previous)
        proc = host_query(args, check=True, capture_output=True, text=True, timeout=25)
        boot = proc.stdout.strip()
        if not re.fullmatch(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", boot) or (previous and boot != previous):
            raise RuntimeError("Unverified trial or changed session")
        previous = boot
        print("Live SSH and Android USB confirmed. Recovery timer renewed for seven minutes.", flush=True)
        sleep(60)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--once", nargs="?", default=None, const="")
    mode.add_argument("--host", help="Pi SSH alias on the debugging workstation")
    mode.add_argument("--hold", metavar="BOOT_ID", help="Pi only, follow this active USB session")
    a = p.parse_args()
    if a.host:
        host(a.host)
    elif a.hold is not None:
        hold(Path("/sys/bus/usb/devices/3-1"), a.hold)
    else:
        print(renew(Path("/sys/bus/usb/devices/3-1"), a.once))
