"""Read a compiled Android policy with libsepol. No host policy changes."""
import ctypes as c
import os
import sys

lib = c.CDLL("libsepol.so.2")
stdio = c.CDLL(None)
stdio.fopen.restype = c.c_void_p
stdio.fopen.argtypes = (c.c_char_p, c.c_char_p)
stdio.fclose.argtypes = (c.c_void_p,)
lib.sepol_set_policydb_from_file.argtypes = (c.c_void_p,)
u32 = c.c_uint32
u16 = c.c_uint16


def checked(func, *args):
    if func(*args):
        raise RuntimeError(func.__name__)


def sid(text):
    ctx = text.encode()
    result = u32()
    checked(lib.sepol_context_to_sid, ctx, c.c_size_t(len(ctx) + 1), c.byref(result))
    return result


def inspect(source, target, kind, perms):
    cls = u16()
    checked(lib.sepol_string_to_security_class, kind.encode(), c.byref(cls))
    bits = {}
    for name in perms.split():
        bit = u32()
        checked(lib.sepol_string_to_av_perm, cls, name.encode(), c.byref(bit))
        bits[name] = bit.value
    result = (u32 * 5)()
    checked(lib.sepol_compute_av, sid("u:r:" + source + ":s0"), sid("u:object_r:" + target + ":s0"),
            cls, u32(sum(bits.values())), result)
    denied = [name for name, mask in bits.items() if not result[0] & mask]
    print(source, target, kind, "denied", denied, flush=True)
    return denied


if __name__ == "__main__":
    fp = stdio.fopen(os.fsencode(sys.argv[1]), b"rb")
    if not fp:
        raise SystemExit("Cannot open policy")
    try:
        checked(lib.sepol_set_policydb_from_file, fp)
    finally:
        stdio.fclose(fp)
    if "write" not in inspect("hal_graphics_allocator_default", "block_device", "blk_file", "write"):
        raise SystemExit("Expected raw block write denial")
    failed = []
    for domain in ("hal_graphics_allocator_default", "hal_graphics_composer_default", "surfaceflinger"):
        failed += inspect(domain, "gpu_device", "dir", "search read open getattr")
        failed += inspect(domain, "gpu_device", "chr_file", "open read write ioctl map getattr")
    if failed:
        raise SystemExit("Missing basic GPU permissions")
    print("PASS basic policy permissions only. Individual ioctl filters and live labels are untested.")
