"""Link the exact H4 media library instructions with an ARM64 argument checker."""
from pathlib import Path
import os
import runpy
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
media = runpy.run_path(str(here / "h4-media-profile.py"))
check = media["check"]


def build(aosp, library, out):
    tools = aosp / "prebuilts/clang/host/linux-x86/clang-r547379/bin"
    check(not os.path.lexists(out) and media["digest"](library) == media["NEW"],
          "Expected the compiled H4 library and a new output")
    data = library.read_bytes()
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        root = Path(tmp)
        def run(*args):
            subprocess.run(args, cwd=root, check=True)
        (root / "call").write_bytes(data[0x1575b8:0x1575c0])
        (root / "code").write_bytes(data[0x1e2620:0x1e2630])
        (root / "sample.S").write_text("""
.section .invoke,"ax"
.global replay
replay:
stp x19, x30, [sp, #-16]!
mov x19, x0
mov x0, xzr
.incbin "call"
ldp x19, x30, [sp], #16
ret
.section .compiled,"ax"
.incbin "code"
""")
        (root / "sample.ld").write_text("""SECTIONS {
    .rodata 0x100000 : { *(.rodata*) }
    .invoke 0x1575ac : { *(.invoke) }
    .profile_target 0x1dff40 : { *(.profile_target) }
    .compiled 0x1e2620 : { *(.compiled) }
    .text : { *(.text*) }
}""")
        target = "--target=aarch64-linux-gnu"
        run(tools / "clang", target, "-c", "sample.S", "-o", "sample.o")
        run(tools / "clang++", target, "-O2", "-ffreestanding", "-fno-rtti", "-fno-exceptions",
            "-c", here / "test-h4-media-profile.cpp", "-o", "test.o")
        run(tools / "ld.lld", "-static", "-T", "sample.ld", "sample.o", "test.o", "-o", "test")
        (root / "test").rename(out)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        sys.exit("Usage: test-h4-media-profile.py AOSP LIBRARY NEW_TEST")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
