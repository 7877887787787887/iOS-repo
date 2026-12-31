"""Trace or guard two optional tunings in the pinned H4 VM CCodec library."""
from pathlib import Path
import hashlib
import os
import runpy
import struct
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
media = runpy.run_path(str(here / "h4-media-profile.py"))
art = media["art"]
check = art["check"]
LIB = "/system/lib64/libsfplugin_ccodec.so"
OLD = "1bbe7f988263a8eef77708fcd0916dd3a65c5d6d25c44428650c4c97589d7524"
TRACE = "3583d5b4ad8dc5b4b8e60efa3ad0d41465eefc0424da4a7a86d9d391c03d9022"
SYSTEM = "8bb5ea737532ca56fd5173e2fb15d77fdf011414495967f709a19379cf6e9575"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identify(data):
    check(data[0x2b0:0x2c0].hex() == "32eeb0b1a7c2b5dcf4411ef60a8a77c4", "Unexpected build ID")
    data[0x2b0:0x2c0] = bytes(16)
    data[0x2b0:0x2c0] = hashlib.sha256(data).digest()[:16]
    return bytes(data)


def trace(library):
    check(sha(library) == OLD, "Wrong H4 codec library")
    data = bytearray(library)
    # Preserve the output usage configuration. Log all results, including
    # C2_BAD_INDEX, using w23 (returned status) instead of the input value.
    check(data[0x21c60:0x21c68].hex() == "100000001c080052"
          and data[0x6c77c:0x6c784].hex() == "ff1a0071e1240054"
          and data[0x6cc20:0x6cc24].hex() == "e44b40f9", "Unexpected output usage code")
    data[0x6c780:0x6c784] = bytes.fromhex("27010014")  # b 0x6cc1c
    data[0x6cc20:0x6cc24] = bytes.fromhex("e403172a")  # mov w4,w23
    fmt = b"[%s] Configured output usage [%#llx]\0"
    msg = b"[%s] usage 0x5200081c status=%d\0"
    check(data.count(fmt) == 1 and len(msg) <= len(fmt), "Unexpected output usage log")
    return identify(data.replace(fmt, msg.ljust(len(fmt), b"\0")))


GUARD = "677179373958344d4c2c540d97a6a40c84eb8b44c991e0827dc596847241e738"
COMBINED = "08ce596a7a419305580587e424205dee99b3ababe30c70c9fd1fc2e7ca5304f2"


def stage(image, mode):
    art["check_copy"](image, media["SYSTEM"])
    diagnostic = mode == "trace"
    if not diagnostic:
        source = Path(mode)
        check(source.is_absolute() and source.is_file() and not source.is_symlink()
              and source.stat().st_size == 910072, "Invalid capability library")
        code = source.read_bytes()
        check(sha(code) == GUARD, "Unrecognized capability library")

    def transform(data):
        if not diagnostic:
            return code
        out = trace(data)
        check(sha(out) == TRACE, "Wrong diagnostic library")
        return out

    art["images"]["update"](image, LIB, "system_lib_file", OLD, transform)
    expected = SYSTEM if diagnostic else COMBINED
    check(art["digest"](image) == expected, "Wrong Codec2 system")
    print("VM Codec2 output usage diagnostic enabled" if diagnostic else
          "VM Codec2 Vorbis capability library verified")
    return expected


SITES = {"query": (0x48fcc, 0x9402105d), "first": (0x4955c, 0x3942e515),
         "second": (0x4956c, 0x3942e515), "start": (0x49598, 0x120002a3),
         "consumer": (0x6c6b8, 0xb0fffda8)}
LAYOUT = """SECTIONS {
 .query 0x48fcc : { *(.query) }
 .first 0x4955c : { *(.first) }
 .second 0x4956c : { *(.second) }
 .start 0x49598 : { *(.start) }
 .consumer 0x6c6b8 : { *(.consumer) }
 .helper 0xcef60 : { *(.text) *(.rodata*) }
 originalQuery = 0xcd140;
 codecLog = 0xcc9c0;
 afterUsage = 0x6c7cc;
 originalParameter = 0x21000;
 configureUsage = 0x6c6bc;
}"""


def compile_guard(aosp, root, video=False):
    bin = aosp / "prebuilts/clang/host/linux-x86/clang-r547379/bin"
    def run(tool, *args):
        subprocess.run([bin / tool, *args], cwd=root, check=True)
    (root / "layout.ld").write_text(LAYOUT)
    target = "--target=aarch64-linux-gnu"
    run("clang++", target, *(["-DH4_VIDEO"] if video else []), "-Os", "-ffreestanding", "-fno-rtti", "-fno-exceptions", "-fPIC",
        "-c", here / "h4-codec-usage.cpp", "-o", "guard.o")
    (root / "calls.S").write_text('#include "h4-codec-calls.inc"\n')
    run("clang", target, "-I", here, "-c", "calls.S", "-o", "calls.o")
    run("ld.lld", "-T", "layout.ld", "-e", "missing", "calls.o", "guard.o", "-o", "guard.elf")
    parts = {}
    for section in [*SITES, "helper"]:
        run("llvm-objcopy", "-O", "binary", "-j", "." + section, "guard.elf", section)
        parts[section] = (root / section).read_bytes()
    return parts


def link(data, parts):
    check(sha(data) == OLD, "Wrong H4 sfplugin")
    ph = 64 + 2 * 56
    check(struct.unpack_from("<II6Q", data, ph) ==
          (1, 5, 0x38000, 0x38000, 0x38000, 0x96f60, 0x96f60, 0x4000),
          "Unexpected load segment")
    out = bytearray(data)
    for key, (address, word) in SITES.items():
        check(len(parts[key]) == 4 and struct.unpack_from("<I", data, address)[0] == word,
              "Unexpected call site")
        out[address:address+4] = parts[key]
    start, code = 0xcef60, parts["helper"]
    check(0 < len(code) < 0xd0000 - start and not any(data[start:0xd0000]),
          "Expected executable segment padding")
    out[start:start + len(code)] = code
    size = 0x96f60 + len(code)
    struct.pack_into("<QQ", out, ph + 32, size, size)
    return identify(out)


def build(system, aosp, output):
    check(not os.path.lexists(output) and art["digest"](system) == art["SYSTEM"],
          "Expected original H4 and a new library path")
    data = subprocess.check_output(["debugfs", "-R", "cat " + LIB, system])
    # llvm-objcopy needs a native temporary directory for executable modes.
    with tempfile.TemporaryDirectory() as tmp:
        out = link(data, compile_guard(aosp, Path(tmp)))
    check(sha(out) == GUARD, "Wrong H4 capability build")
    with output.open("xb") as f:
        f.write(out)
    print("Verified H4 ARM64 codec library", GUARD)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        sys.exit("Usage: h4-codec-usage.py H4_SYSTEM_IMG AOSP NEW_LIBRARY")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
