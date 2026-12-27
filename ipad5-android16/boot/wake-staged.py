"""Pulse the dedicated KEY_WAKEUP button of a disposable J72t QEMU guest."""
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys


def wake(work):
    if (work.parent != Path("/dev/shm") or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077):
        raise ValueError("Expected a private staged guest")
    args = (work / "args").read_text().split()
    timers = [s for s in args if s.startswith("j72t_return=")]
    service = timers == ["j72t_return=420-dual"] and all(
        (work / name).is_file() for name in ("adbe-preview", "h4-selftest", "touch-enabled"))
    if "nr_cpus=2" not in args or (timers and not service):
        raise ValueError("Expected the dual CPU guest")
    code = subprocess.check_output(["fdtget", "-t", "i", work / "virt.dtb",
                                    "/gpio-keys/poweroff", "linux,code"], text=True)
    if code.strip() != "143":
        raise ValueError("Guest button is not mapped to KEY_WAKEUP")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
        sock.settimeout(4)
        sock.connect(str(work / "wake.sock"))
        with sock.makefile("rb") as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise ValueError("Missing QMP greeting")
            # On QEMU virt this pulses GPIO3. Only use the remapped device tree.
            for command in ("qmp_capabilities", "system_powerdown"):
                sock.sendall(json.dumps({"execute": command}).encode() + b"\n")
                while True:
                    response = json.loads(stream.readline())
                    if "event" not in response:
                        break
                if "return" not in response:
                    raise RuntimeError("Guest button request failed")
    print("QEMU accepted the button pulse. Verify Android wake separately.")


if __name__ == "__main__":
    wake(Path(sys.argv[1]).resolve(strict=True))
