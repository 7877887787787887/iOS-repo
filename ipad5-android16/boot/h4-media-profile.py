"""Build the default audio picture-profile change for the exact H4 ARM64 VM only."""
import hashlib
import os
from pathlib import Path
import runpy
import struct
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
art = runpy.run_path(str(here / "h4-app-art.py"))
check, digest = art["check"], art["digest"]
LIB = "/system/lib64/libstagefright.so"
OLD = "9438232e366e13e41a63d46994ac57b18f8694ec0068426c7a5611458f8c71d7"
NEW = "5a984fb48f42c9b86386011f821b4284518d6c2f46c1f1041cc014a583c0f979"
SYSTEM = "dac63ce71c6cf6e17021142c435ed18144fab17affee77ec6a088319e2c75e54"
LAYOUT = """SECTIONS {
 .caller 0x1575b8 : { *(.caller) }
 updatePictureProfile = 0x1dff40;
 .text 0x1e2620 : { *(.text) }
}
"""


def stage(image, library):
    clock = runpy.run_path(str(here / "h4-clock-canvas.py"))
    art["check_copy"](image, clock["COMBINED"])
    check(library.is_absolute() and library.is_file() and not library.is_symlink()
          and library.stat().st_size == 2079968, "Expected private H4 media library")
    data = library.read_bytes()
    check(hashlib.sha256(data).hexdigest() == NEW, "Wrong media library")
    art["images"]["update"](image, LIB, "system_lib_file", OLD, lambda _: data)
    check(digest(image) == SYSTEM, "Unexpected H4 media system")
    print("VM MediaCodec audio profile library verified")
    return SYSTEM


def link(data, call, code, video=False):
    check(hashlib.sha256(data).hexdigest() == OLD, "Only the original H4 ARM64 libstagefright is supported")
    expected = ("620340f9e303152a0100001408e041b95f0000f10009417a6008407a0419427ae2079f1a3ff6ff17"
                if video else "08e041b91f090071e2079f1a45f6ff17")
    check(call.hex() == "e00313aa192c0294" and code.hex() == expected,
          "Unexpected profile code or target")
    # The paired AOSP package has 16 KiB segments. Use the existing alignment
    # before .data.rel.ro without changing page boundaries or permissions.
    ph = 64 + 2 * 56
    check(struct.unpack_from("<II6Q", data, ph) ==
          (1, 5, 0x94000, 0x94000, 0x94000, 0x14e610, 0x14e610, 0x4000)
          and data[0x1e2610:0x1e2620 + len(code)] == bytes(16 + len(code))
          and data[0x157560:0x157564].hex() == "f503052a"
          and data[0x157570:0x157574].hex() == "fb0302aa"
          and data[0x1575b4:0x1575c0].hex() == "e10316aa2200805261220294"
          and data[0x4b72a:0x4b731] == b"audio/\0"
          and data[0x12f454:0x12f458].hex() == "48008052"
          and data[0x12f460:0x12f464].hex() == "68e201b9"
          and data[0x155814:0x155818].hex() == "88e241b9",
          "Unexpected MediaCodec layout")
    result = bytearray(data)
    size = 0x14e620 + len(code)
    struct.pack_into("<QQ", result, ph + 32, size, size)
    result[0x1575b8:0x1575c0] = call
    result[0x1e2620:0x1e2620 + len(code)] = code
    # Give the resulting library its own build ID for diagnostics.
    check(data[0x2e8:0x2f8].hex() == "ba2fc14d4e8bfea91c011e868ec74344", "Wrong original ID")
    result[0x2e8:0x2f8] = bytes(16)
    result[0x2e8:0x2f8] = hashlib.sha256(result).digest()[:16]
    return bytes(result)


def compile_profile(aosp, root, video=False):
    tools = aosp / "prebuilts/clang/host/linux-x86/clang-r547379/bin"
    (root / "profile.ld").write_text(LAYOUT)
    # The matching configure call holds this in x19 and the format in x1.
    caller = '.section .caller,"ax"\nmov x0,x19\nbl configureProfile\n'
    if video:
        # configure keeps the sp<Surface> reference in x27 and flags in w21.
        caller += ('.text\n.global configureProfile\nconfigureProfile:\n'
                   'ldr x2,[x27]\nmov w3,w21\nb configureVideo\n')
    (root / "call.S").write_text(caller)
    def run(tool, *args):
        subprocess.run([tools / tool, *args], cwd=root, check=True)
    target = "--target=aarch64-linux-gnu"
    run("clang++", target, *(["-DH4_VIDEO"] if video else []), "-O2", "-ffreestanding", "-fno-exceptions", "-fno-rtti", "-fPIC",
        "-c", here / "h4-audio-profile.cpp", "-o", "profile.o")
    run("clang", target, "-c", "call.S", "-o", "call.o")
    run("ld.lld", "-T", "profile.ld", "-e", "configureProfile", "call.o", "profile.o", "-o", "profile.elf")
    for section, name in ((".text", "code"), (".caller", "call")):
        run("llvm-objcopy", "-O", "binary", "-j", section, "profile.elf", name)
    return (root / "call").read_bytes(), (root / "code").read_bytes()


def build(system, aosp, output):
    check(not os.path.lexists(output) and digest(system) == art["SYSTEM"], "Expected H4 and a new output")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        root = Path(tmp)
        data = subprocess.check_output(["debugfs", "-R", "cat " + LIB, system])
        new = link(data, *compile_profile(aosp, root))
        check(hashlib.sha256(new).hexdigest() == NEW, "Unexpected media build")
        with output.open("xb") as f:
            f.write(new)
    print("Verified H4 ARM64 libstagefright", NEW)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        sys.exit("Usage: h4-media-profile.py H4_SYSTEM_IMG AOSP NEW_LIBRARY")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
