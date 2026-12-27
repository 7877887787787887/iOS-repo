"""Use a pseudo-terminal to test the RAM sender and the paired Pi parser."""
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import pty
import runpy
import select
import subprocess
import sys
import tty

here = Path(__file__).resolve().parent
watch = runpy.run_path(str(here / "watch-j72t.py"))
reader = watch["EarlyReader"]()
report = watch["RecoveryWatch"]()
master, slave = pty.openpty()
try:
    tty.setraw(slave)
    with TemporaryDirectory() as tmp:
        state = Path(tmp) / "state"
        source = (here / "ans-ram-status.sh").read_text()
        source = source.replace("/dev/ttyGS0", os.ttyname(slave))
        source = source.replace("/sys/class/udc/$controller/state", str(state))
        script = source + """
bb=$1
usb_bound=1
ram_usb "$2"
"""
        def emit(marker):
            subprocess.run([sys.argv[1], "sh", "-ec", script, "sh", sys.argv[1], marker],
                           check=True, timeout=4)

        state.write_text("not attached\n")
        emit("checking")
        assert not select.select([master], [], [], 0.1)[0]
        state.write_text("configured\n")
        for marker in ("checking", "memory", "verified", "loaded", "released",
                       "hold-complete", "hold-complete", "checking", "hold-memory",
                       "hold-sampled", "hold-absent"):
            emit(marker)
            stages = []
            while not stages:
                assert select.select([master], [], [], 1)[0], marker
                stages.extend(reader.feed(os.read(master, 3)))
            assert stages == ["ram-" + marker]
            messages = list(report.update(None, stages))
            if marker == "hold-complete":
                assert bool(messages) == first
                if first:
                    assert "loaded and released" in messages[0]
                first = False
            elif marker == "hold-sampled":
                assert "No transfer attempted" in messages[0]
            elif marker == "hold-absent":
                assert "no matching controller" in messages[0]
            elif marker == "hold-memory":
                assert "stopped at memory" in messages[0]
            else:
                first = True
                assert not messages
        print("PASS detached, fragmented serial status, duplicate hold and memory failure")
finally:
    os.close(master)
    os.close(slave)
