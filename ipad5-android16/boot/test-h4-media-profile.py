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
    video = runpy.run_path(str(here / "h4-video-codecs.py"))
    digest = media["digest"](library)
    pair = digest == video["MEDIA"]
    check(not os.path.lexists(out) and (pair or digest == media["NEW"]),
          "Expected the compiled H4 library and a new output")
    data = library.read_bytes()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        def run(*args):
            subprocess.run(args, cwd=root, check=True)
        (root / "call").write_bytes(data[0x1575b8:0x1575c0])
        (root / "code").write_bytes(data[0x1e2620:(0x1e2648 if pair else 0x1e2630)])
        (root / "sample.S").write_text("""
.section .invoke,"ax"
.global replay
replay:
stp x19, x30, [sp, #-16]!
#ifdef H4_VIDEO
stp x21, x27, [sp, #-16]!
mov w21, w3
mov x27, x2
#endif
mov x19, x0
mov x0, xzr
.incbin "call"
#ifdef H4_VIDEO
ldp x21, x27, [sp], #16
#endif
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
}""".replace("0x1575ac", "0x1575a0" if pair else "0x1575ac"))
        flags = ["-DH4_VIDEO"] if pair else []
        target = "--target=aarch64-linux-gnu"
        run(tools / "clang", target, *flags, "-c", "sample.S", "-o", "sample.o")
        run(tools / "clang++", target, *flags, "-O2", "-ffreestanding", "-fno-rtti", "-fno-exceptions",
            "-c", here / "test-h4-media-profile.cpp", "-o", "test.o")
        run(tools / "ld.lld", "-static", "-T", "sample.ld", "sample.o", "test.o", "-o", "test")
        with out.open("xb") as f:
            f.write((root / "test").read_bytes())
        out.chmod(0o700)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        sys.exit("Usage: test-h4-media-profile.py AOSP LIBRARY NEW_TEST")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
