"""Isolate the H4 Codec2 selector in an offline copy. No VM devices or APEX swaps."""
import os
from pathlib import Path
import runpy
import shutil
import sys
import tempfile

images = runpy.run_path(str(Path(__file__).with_name("responsive-images.py")))
check, digest = images["check"], images["digest"]
BASE = "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad"
TARGET = "2e13bba179650c3f809623f92626dacf99a08cb11f9061a05b541cde79e2d1ae"
PROP = "95d615784d559b1fea069665277850ba82a26117bccc4bd15f992b347596d17d"
END = b"# end of file\n"
SETTING = b"media.c2.hal.selection=aidl\n"


def select(source):
    check(source.endswith(END) and b"media.c2.hal.selection" not in source,
          "Unexpected H4 codec settings")
    return source[:-len(END)] + SETTING + END


def stage(copy):
    check(copy.is_file() and not copy.is_symlink() and copy.stat().st_nlink == 1
          and copy.stat().st_size == 128 << 20 and digest(copy) == BASE, "Expected H4 vendor copy")
    images["update"](copy, "/build.prop", "vendor_file", PROP, select, mode="0600")
    check(digest(copy) == TARGET, "Unexpected vendor candidate, check debugfs version")


def build(source, output):
    check(source.is_file() and not source.is_symlink() and source.stat().st_size == 128 << 20
          and not output.exists() and not output.is_symlink(), "Expected H4 input and new output")
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        dest = Path(tmp) / "candidate.img"
        shutil.copyfile(source, dest)
        stage(dest)
        os.link(dest, output)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("Usage: h4-codec-candidate.py H4_VENDOR NEW_OFFLINE_IMAGE")
    build(Path(sys.argv[1]), Path(sys.argv[2]))
    print(TARGET, sys.argv[2])
