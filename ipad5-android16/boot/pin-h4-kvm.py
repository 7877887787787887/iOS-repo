"""Run only this test's QEMU with distinct host cores for KVM vCPUs."""
import os
from pathlib import Path
import subprocess
import sys
import time

if __name__ == "__main__":
    if sys.argv[1:2] != ["qemu-system-aarch64"] or os.sched_getaffinity(0) != {1, 2, 3}:
        raise SystemExit("Requires split affinity H4 VM")
    with subprocess.Popen([*sys.argv[1:], "-name", "debug-threads=on"]) as child:
        try:
            tasks = Path("/proc") / str(child.pid) / "task"
            for _ in range(200):
                if child.poll() is not None:
                    raise RuntimeError("QEMU exited before pinning")
                cores = {}
                for entry in tasks.iterdir():
                    try:
                        name = (entry / "comm").read_text().strip()
                    except FileNotFoundError:
                        continue
                    if name in ("CPU 0/KVM", "CPU 1/KVM"):
                        cores[int(name[4])+2] = int(entry.name)
                if len(cores) == 2:
                    break
                time.sleep(.01)
            else:
                raise RuntimeError("Could not identify both KVM workers")
            for cpu, tid in cores.items():
                os.sched_setaffinity(tid, {cpu})
                if os.sched_getaffinity(tid) != {cpu}:
                    raise RuntimeError("Unexpected worker affinity")
            print("VM KVM worker cores verified 2 and 3", flush=True)
        except BaseException:
            child.kill()
            raise
        sys.exit(child.wait())
