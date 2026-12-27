"""Report only fixed milestones from the isolated guest's kernel log."""
import mmap
from pathlib import Path
import sys
import time

START = b"Booting Linux on physical CPU 0x0"
EVENTS = (
    ("virtual display", b"Initialized vkms"),
    ("Android kernel", b"Kernel command line: rdinit=/j72t-preinit"),
    ("preinit", b"Run /j72t-preinit as init process"),
    ("storage identity", b"J72t board, nonzero HMB and Omarchy partition identity matched"),
    ("system digest", b"system.img: OK"),
    ("vendor digest", b"vendor.img: OK"),
    ("first stage", b"init first stage started!"),
    ("second stage", b"init second stage started!"),
    ("SELinux enforcing", b"enforcing=1 old_enforcing=0"),
    ("ADB daemon running", b"service 'adbd' requested start, but it is already running"),
    ("zygote", b"started service 'zygote' has pid"),
    ("SurfaceFlinger", b"started service 'surfaceflinger' has pid"),
    ("Zygote termination", b"Sending signal 9 to service 'zygote' (pid "),
    ("SurfaceFlinger termination", b"Sending signal 9 to service 'surfaceflinger' (pid "),
    ("repeated graphics failures", b"'vendor.graphics.allocator' exited 4 times before boot completed"),
    ("boot completed", b"processing action (sys.boot_completed=1)"),
    ("return requested", b"J72t trial deadline reached, requesting Orchard return"),
    ("Orchard kernel", b"Kernel command line: root=PARTUUID="),
    ("Orchard init", b"Run /init as init process"),
)


def observe(path, timeout, vkms=False):
    seen = set()
    required = {"Android kernel", "preinit", "first stage", "second stage", "Orchard kernel", "Orchard init"}
    if vkms:
        required.add("virtual display")
    start = time.monotonic()
    offset = -1
    while time.monotonic() - start < timeout:
        if path.is_file() and path.stat().st_size == 2 << 30:
            break
        time.sleep(0.2)
    else:
        raise RuntimeError("Missing 2 GiB guest memory file")
    with path.open("rb") as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as ram:
        while path.exists() and time.monotonic() - start < timeout:
            if offset < 0 or ram[offset:offset+len(START)] != START:
                offset = ram.find(START)
            if offset >= 0:
                log = ram[offset:offset+524288]
                orchard = b"Kernel command line: root=PARTUUID=" in log
                for name, marker in EVENTS:
                    if name.startswith("Orchard") != orchard or name in seen:
                        continue
                    if marker in log:
                        print(f"{time.monotonic()-start:.1f}s observed {name}", flush=True)
                        seen.add(name)
                if required <= seen:
                    if "boot completed" not in seen:
                        print("Android boot completion was not observed. Only the return path passed.", flush=True)
                    return
            time.sleep(1)
    raise SystemExit("Incomplete Android to Orchard transition")


if __name__ == "__main__":
    observe(Path("ram"), int(sys.argv[1]), "--vkms" in sys.argv[2:])
