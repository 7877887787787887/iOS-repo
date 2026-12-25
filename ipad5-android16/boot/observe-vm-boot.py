"""Time selected init messages from a running, disposable J72t NVMe VM."""
import argparse
import mmap
import os
from pathlib import Path
import time


def elapsed(start):
    return time.clock_gettime(time.CLOCK_BOOTTIME) - start


def observe(pid):
    process = Path("/proc") / str(pid)
    args = (process / "cmdline").read_bytes().decode().strip("\0").split("\0")
    if (Path(args[0]).name != "qemu-system-aarch64" or "rdinit=/test-init" not in " ".join(args)
            or not (process / "cwd").resolve().name.startswith("nvme-vm-")):
        raise ValueError("Expected a local test-nvme-vm.sh process")
    memory, = [Path(part.split("=", 1)[1]) for arg in args for part in arg.split(",")
               if part.startswith("mem-path=/dev/shm/j72-ram-")]
    if not memory.is_file() or memory.is_symlink() or memory.stat().st_uid != os.getuid():
        raise ValueError("Expected owned synthetic guest RAM")
    start = float((process / "stat").read_text().rsplit(")", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK")
    marks = [b"system.img: OK", b"init first stage started!", b"init second stage started!",
             b"Activated 38 packages", b"started service 'zygote' has pid",
             b"started service 'surfaceflinger' has pid", b"sid=u:r:system_server:s0",
             b"started service 'artd' has pid", b"processing action (sys.boot_completed=1)"]
    print("Seconds since QEMU started. Each value is a first-observation upper bound.", flush=True)
    with memory.open("rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as ram:
        offset = -1
        while process.exists() and memory.exists():
            if offset < 0:
                cursor = 0
                while (pos := ram.find(b"Booting Linux on physical CPU 0x0", cursor)) >= 0:
                    if ram.find(b"Run /test-init", pos, pos + 2097144) >= 0:
                        offset = pos
                        break
                    cursor = pos + 1
                if offset < 0:
                    time.sleep(1)
                    continue
            log = ram[offset:offset + 2097144]
            if b"Kernel panic" in log:
                raise RuntimeError("Kernel panic in VM")
            for item in marks.copy():
                if item in log:
                    print(f"{elapsed(start):.1f} {item.decode()}", flush=True)
                    marks.remove(item)
                    if item.endswith(b"(sys.boot_completed=1)"):
                        return
            time.sleep(0.5)
    raise RuntimeError("VM ended before init boot completion was observed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pid", type=int)
    observe(parser.parse_args().pid)
