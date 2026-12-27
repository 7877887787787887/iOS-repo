"""J72t load/unload rehearsal. No reboot, storage operations or kernel execution."""
import argparse
import ctypes
from contextlib import contextmanager
import gzip
import hashlib
import os
from pathlib import Path
import signal
import tempfile

PINS = {
    "linux": "e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8",
    "initrd": "7f0a3c10d660baef2f337bc3fdccaf28a7248cce2602a3f0564a4bcd2d47206a",
    "required-args.txt": "fb1ea309e40dd4be0ca739b2a3aee14eca5c8d9fe4b01281f465a3ac0b9aab93",
}

SENDER = {
    "Image": "d84f1996eafe8b181707ab9d29186fcb37da3bd3add6c124aa150bf2e9e4a438",
    "initrd": "f6495e58395b8f78696a544548d7e89b429cbe2941627f541e3d3cbac9b7f6b3",
    "sender.args": "fb0633caca42350f484862023b2a661d2a7838e9e5acaef3cf6d498d16b9e51b",
}

RECEIVER = {
    "Image": "489ddba6e0ff2f56428e09d3d0fc67e4622a979c4029784699a91c7ba8326c15",
    "initrd": "c96a792c43f7d0e56fad767407bcec6484d5b1ac745926e8668e94d899f54b04",
    "receiver.args": "0a5a478b4905998a4b0266f964c8b4c195be5dd88aa9c043b731451e66ff5441",
}


def require(ok, reason):
    if not ok:
        raise RuntimeError(reason)


def verified(folder, name, pins=PINS):
    path = folder / name
    require(path.is_file() and not path.is_symlink() and path.stat().st_size < 32 << 20,
            "Unexpected input file")
    data = path.read_bytes()
    require(hashlib.sha256(data).hexdigest() == pins[name], "Wrong " + name)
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


def main(folder, receiver=False, sender=False, opaque=False):
    require(os.uname().machine == "aarch64" and os.sysconf("SC_PAGE_SIZE") == 16384
            and os.uname().release == "7.3.0-rc1-orchard-apple-16k", "Wrong Orchard kernel")
    require(Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2] ==
            [b"apple,j72t", b"apple,s8003"], "Wrong board")
    require(Path("/proc/sys/kernel/kexec_load_disabled").read_text().strip() == "0"
            and not Path("/run/systemd/shutdown/scheduled").exists(), "Load unavailable")
    require(not opaque or sender or receiver, "Select sender or receiver for opaque scanout")
    if sender:
        pins = dict(SENDER)
        if opaque:
            pins["initrd"] = "deceb03443706aea79c0386a6c21087f8ec6dcd7ee41ada33126ae9922ac3e34"
        args = verified(folder, "sender.args", pins).rstrip(b"\n")
        kernel = verified(folder, "Image", pins)
        initrd = verified(folder, "initrd", pins)
    elif receiver:
        pins = dict(RECEIVER)
        if opaque:
            pins["initrd"] = "3eb9437d617a4f2d8117f6aa4ef6db49b18fedc136f585950cd6a5d5c77cbfd3"
        args = verified(folder, "receiver.args", pins).rstrip(b"\n")
        kernel = verified(folder, "Image", pins)
        initrd = verified(folder, "initrd", pins)
    else:
        args = verified(folder, "required-args.txt").rstrip(b"\n")
        kernel = gzip.decompress(verified(folder, "linux"))
        initrd = verified(folder, "initrd")
    require(kernel[56:60] == b"ARMd" and len(kernel) == (21322240 if sender else 23894528), "Invalid Image")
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
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--receiver", action="store_true")
    group.add_argument("--sender", action="store_true")
    parser.add_argument("--opaque-scanout", action="store_true")
    parser.add_argument("folder", type=Path)
    options = parser.parse_args()
    main(options.folder, options.receiver, options.sender, options.opaque_scanout)
