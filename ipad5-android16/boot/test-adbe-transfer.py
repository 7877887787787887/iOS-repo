"""Private J72t PRIME lifetime test. Never set a mode, plane or CRTC."""
import ctypes as c
import errno
import fcntl
import mmap
import os
from pathlib import Path
import socket
import struct
import sys

CARD = "/dev/dri/card1"
PANEL = Path("/sys/class/drm/card1-eDP-1")
WIDTH = 1536
ROUNDS = 12
HEIGHTS = (48, 2048, 2048, 2048)
U = c.c_uint32


def check(value, label):
    if not value:
        raise RuntimeError(label)


def panel():
    board = Path("/proc/device-tree/compatible").read_bytes().split(b"\0")
    check(b"apple,j72t" in board and b"apple,s8003" in board,
          "wrong tablet")
    check(Path("/sys/class/drm/card1/device/driver").resolve().name == "apple-adbe",
          "wrong controller")
    for key, expected in (("status", "connected"), ("enabled", "enabled"), ("modes", "1536x2048")):
        check((PANEL / key).read_text().splitlines()[0] == expected, key)


def call(fn, *args):
    c.set_errno(0)
    rc = fn(*args)
    if rc:
        err = -rc if rc < -1 else c.get_errno()
        raise OSError(err, fn.__name__)


def pixels(fd, height, seed, write):
    # DMA_BUF_IOCTL_SYNC brackets CPU access to private linear buffers.
    flags = 2 if write else 1
    row = struct.pack("<I", 0xff000000 | seed * 0x10203) * WIDTH
    size = len(row) * height
    with mmap.mmap(fd, size, access=mmap.ACCESS_WRITE if write else mmap.ACCESS_READ) as view:
        fcntl.ioctl(fd, 0x40086200, struct.pack("Q", flags))
        try:
            block = row * 16
            for offset in range(0, size, len(block)):
                if write:
                    view[offset:offset + len(block)] = block
                else:
                    check(view[offset:offset + len(block)] == block, f"corrupt {seed} at {offset}")
        finally:
            fcntl.ioctl(fd, 0x40086200, struct.pack("Q", flags | 4))


def send(sock, card, seed, height):
    handle, pitch, size, dma = U(), U(), c.c_uint64(), c.c_int()
    call(lib.drmModeCreateDumbBuffer, card, WIDTH, height, 32, 0,
         c.byref(handle), c.byref(pitch), c.byref(size))
    try:
        check(pitch.value == WIDTH * 4 and size.value >= pitch.value * height, "layout")
        call(lib.drmPrimeHandleToFD, card, handle, os.O_CLOEXEC | os.O_RDWR, c.byref(dma))
        try:
            pixels(dma.value, height, seed, True)
            check(socket.send_fds(sock, [bytes([seed])], [dma.value]) == 1, "short send")
        finally:
            os.close(dma.value)
    finally:
        call(lib.drmModeDestroyDumbBuffer, card, handle)


def register(card, handle, fmt):
    fb = U()
    arr = U * 4
    call(lib.drmModeAddFB2, card, WIDTH, 2048, int.from_bytes(fmt, "little"),
         arr(handle.value), arr(WIDTH * 4), arr(), c.byref(fb), 0)
    check(fb.value, "missing framebuffer")
    return fb


def receive(sock, card, native):
    baseline = len(os.listdir("/proc/self/fd"))
    accepted = 0
    for n in range(ROUNDS):
        frames, handles = [], []
        try:
            for i, height in enumerate(HEIGHTS):
                seed = n * len(HEIGHTS) + i + 1
                msg, fds, flags, _ = socket.recv_fds(sock, 1, 1)
                check(msg == bytes([seed]) and len(fds) == 1 and not flags, "missing fd")
                with os.fdopen(fds[0], "rb", buffering=0) as dma:
                    check(sock.recv(1) == b"R", "sender release")
                    handle = U()
                    call(lib.drmPrimeFDToHandle, card, dma.fileno(), c.byref(handle))
                    check(handle.value and handle.value not in handles, "aliased allocation")
                    handles.append(handle.value)
                # Only the imported GEM handle survives. Re-export and check every pixel.
                copy = c.c_int()
                call(lib.drmPrimeHandleToFD, card, handle, os.O_CLOEXEC | os.O_RDWR, c.byref(copy))
                try:
                    pixels(copy.value, height, seed, False)
                finally:
                    os.close(copy.value)
                if i:
                    frames.append(register(card, handle, b"XR24"))
                    try:
                        frames.append(register(card, handle, b"AR24"))
                        accepted += 1
                    except OSError as exc:
                        if exc.errno != errno.EINVAL:
                            raise
        finally:
            for fb in frames:
                call(lib.drmModeRmFB, card, fb)
            for handle in handles:
                call(lib.drmCloseBufferHandle, card, U(handle))
        check(len(os.listdir("/proc/self/fd")) == baseline, "receiver fd leak")
        sock.sendall(b"K")
    panel()
    print(f"PRIME {ROUNDS * len(HEIGHTS)} verified, XR24 {ROUNDS * 3}, AR24 {accepted}", flush=True)
    expected = ROUNDS * 3 if native else 0
    check(accepted == expected, f"AR24 accepted {accepted}, expected {expected}")


if __name__ == "__main__":
    check(sys.argv[1:] in ([], ["--xr24-control"]), "usage: test-adbe-transfer.py [--xr24-control]")
    panel()
    lib = c.CDLL("libdrm.so.2", use_errno=True)
    parent, child = socket.socketpair(socket.AF_UNIX, socket.SOCK_SEQPACKET)
    pid = os.fork()
    if not pid:
        parent.close()
        child.settimeout(15)
        with child, open(CARD, "r+b", buffering=0) as card:
            receive(child, card.fileno(), len(sys.argv) == 1)
        sys.exit(0)
    child.close()
    parent.settimeout(15)
    try:
        with parent, open(CARD, "r+b", buffering=0) as card:
            baseline = len(os.listdir("/proc/self/fd"))
            for n in range(ROUNDS):
                for i, height in enumerate(HEIGHTS):
                    send(parent, card.fileno(), n * len(HEIGHTS) + i + 1, height)
                    parent.sendall(b"R")
                check(parent.recv(1) == b"K", "receiver failed")
                check(len(os.listdir("/proc/self/fd")) == baseline, "sender fd leak")
    finally:
        status = os.waitpid(pid, 0)[1]
    if status:
        sys.exit(1)
    print("PASS", "XR24 control only" if len(sys.argv) > 1 else "native AR24")
