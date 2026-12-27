"""J72t load/unload rehearsal. No reboot, storage operations or kernel execution."""
import ctypes
from contextlib import contextmanager
import gzip
import hashlib
import os
from pathlib import Path
import signal
import sys
import tempfile

PINS = {
    "linux": "e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8",
    "initrd": "7f0a3c10d660baef2f337bc3fdccaf28a7248cce2602a3f0564a4bcd2d47206a",
    "required-args.txt": "fb1ea309e40dd4be0ca739b2a3aee14eca5c8d9fe4b01281f465a3ac0b9aab93",
}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verified(folder, name):
    path = folder / name
    require(path.is_file() and not path.is_symlink() and path.stat().st_size < 32 << 20,
            "Unexpected input file")
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == PINS[name], "Wrong " + name)
    return data


def rehearse(load, state):
    require(state() == "0", "Refusing to replace an existing kernel")
    load(False)
    try:
        require(state() == "1", "Kernel load was not confirmed")
    finally:
        load(True)
        require(state() == "0", "Kernel unload was not confirmed")


@contextmanager
def readonly(payload):
    with tempfile.TemporaryDirectory(dir="/dev/shm") as tmp:
        path = Path(tmp) / "payload"
        path.write_bytes(payload)
        with path.open("rb") as file:
            path.unlink()
            yield file


def main(folder):
    require(os.uname().machine == "aarch64" and os.sysconf("SC_PAGE_SIZE") == 16384
            and os.uname().release == "7.3.0-rc1-orchard-apple-16k", "Wrong Orchard kernel")
    require(Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2] ==
            [b"apple,j72t", b"apple,s8003"], "Wrong board")
    require(Path("/proc/sys/kernel/kexec_load_disabled").read_text().strip() == "0"
            and not Path("/run/systemd/shutdown/scheduled").exists(), "Load unavailable")
    args = verified(folder, "required-args.txt").rstrip(b"\n")
    kernel = gzip.decompress(verified(folder, "linux"))
    initrd = verified(folder, "initrd")
    require(kernel[56:60] == b"ARMd" and len(kernel) == 23894528, "Invalid Image")
    syscall = ctypes.CDLL(None, use_errno=True).syscall
    syscall.restype = ctypes.c_long
    with readonly(kernel) as image, readonly(initrd) as ram:
        def load(unload):
            # Linux arm64 __NR_kexec_file_load and KEXEC_FILE_UNLOAD.
            result = syscall(294, -1 if unload else image.fileno(), -1 if unload else ram.fileno(),
                             ctypes.c_ulong(0 if unload else len(args) + 1),
                             ctypes.c_char_p(None if unload else args), ctypes.c_ulong(int(unload)))
            if result != 0:
                err = ctypes.get_errno()
                raise OSError(err, ("Unload" if unload else "Load") + " failed: " + os.strerror(err))

        old = signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGHUP, signal.SIGINT, signal.SIGTERM})
        try:
            rehearse(load, lambda: Path("/sys/kernel/kexec/loaded").read_text().strip())
        finally:
            signal.pthread_sigmask(signal.SIG_SETMASK, old)
    print("PASS 0 -> 1 -> 0 kernel and recovery ramdisk load only. No execution.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
