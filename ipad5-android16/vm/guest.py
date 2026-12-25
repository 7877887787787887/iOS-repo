"""Check the private J72t QEMU test process before using its local monitor."""
import fcntl
import os
from pathlib import Path
import socket
import struct
import sys

os.umask(0o077)
if sys.flags.optimize:
    raise SystemExit("The guest checks require assertions")
pid = int(Path("android.pid").read_text().strip())
proc = Path("/proc") / str(pid)
start = (proc / "stat").read_text().split()[21]


def valid():
    try:
        args = (proc / "cmdline").read_bytes().split(b"\0")
        def value(key):
            if args.count(key) != 1:
                return None
            return args[args.index(key) + 1]
        return (Path("android.pid").read_text().strip() == str(pid)
                and proc.stat().st_uid == os.getuid()
                and (proc / "stat").read_text().split()[21] == start
                and (proc / "exe").resolve().name == "qemu-system-aarch64"
                and value(b"-initrd") in (b"preview.cpio.lz4", b"android.cpio")
                and value(b"-m") == b"6144" and value(b"-nic") == b"none"
                and value(b"-monitor") == b"unix:android.sock,server=on,wait=off"
                and b"androidboot.hardware=j72t" in (value(b"-append") or b"").split()
                and not set(args).intersection({b"-drive", b"-blockdev", b"-netdev", b"-hda"}))
    except (OSError, ValueError, IndexError):
        return False


def private_monitor():
    if not valid():
        raise RuntimeError("Expected the isolated J72t guest")
    guard = open(".j72t-monitor.lock", "a")
    fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    return guard


def connect(*, qmp=False):
    if qmp:
        args = (proc / "cmdline").read_bytes().split(b"\0")
        if (args.count(b"-qmp") != 1 or args[args.index(b"-qmp") + 1] !=
                b"unix:input.sock,server=on,wait=off" or
                Path("vm-profile").read_text().strip() != "home-trial"):
            raise RuntimeError("Expected a local home-trial input monitor")
    s = socket.socket(socket.AF_UNIX)
    s.settimeout(20)
    s.connect("input.sock" if qmp else "android.sock")
    peer = struct.unpack("3i", s.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if peer[:2] != (pid, os.getuid()) or not valid():
        s.close()
        raise RuntimeError("Wrong guest monitor")
    return s
