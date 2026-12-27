"""Exercise J72t buffer sharing on Omarchy without touching the active framebuffer."""
import ctypes as c
import os
from pathlib import Path

drm = c.CDLL("libdrm.so.2", use_errno=True)
u32 = c.c_uint32
ptr = c.byref


def call(name, *args):
    ret = getattr(drm, name)(*args)
    if ret:
        raise OSError(c.get_errno() or abs(ret), name)


def probe():
    board = Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2]
    if board != [b"apple,j72t", b"apple,s8003"]:
        raise RuntimeError("Expected J72t S8003")
    nodes = {}
    for node in Path("/sys/class/drm").iterdir():
        driver = (node / "device/driver").resolve().name
        if node.name.startswith("card") and "-" not in node.name and driver == "apple-adbe":
            nodes["display"] = node.name
        if node.name.startswith("renderD") and driver == "powervr":
            nodes["gpu"] = node.name
    handle, pitch, size = u32(), u32(), c.c_uint64()
    share, imported = c.c_int(-1), u32()
    with open("/dev/dri/" + nodes["display"], "r+b", buffering=0) as display, \
            open("/dev/dri/" + nodes["gpu"], "r+b", buffering=0) as gpu:
        fd = display.fileno()
        call("drmModeCreateDumbBuffer", fd, u32(64), u32(64), u32(32), 0, ptr(handle), ptr(pitch), ptr(size))
        try:
            if pitch.value < 256 or size.value < pitch.value * 64:
                raise RuntimeError("Short display buffer")
            print("PASS ADBE allocation", size.value, "bytes")
            call("drmPrimeHandleToFD", fd, handle, os.O_CLOEXEC | os.O_RDWR, ptr(share))
            try:
                call("drmPrimeFDToHandle", gpu.fileno(), share, ptr(imported))
                call("drmCloseBufferHandle", gpu.fileno(), imported)
                print("PASS ADBE to PowerVR PRIME import")
            finally:
                os.close(share.value)
        finally:
            call("drmModeDestroyDumbBuffer", fd, handle)


if __name__ == "__main__":
    probe()
