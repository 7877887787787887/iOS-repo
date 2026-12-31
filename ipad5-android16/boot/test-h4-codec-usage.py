"""Compare the paired source patch with the H4 capability helper in isolation."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
sf = Path("frameworks/av/media/codec2/sfplugin")


def prepare(aosp, out):
    out.mkdir(mode=0o700)
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / sf
        root.mkdir(parents=True)
        for f in ("CCodecConfig.h", "CCodec.cpp", "CCodecBufferChannel.h", "CCodecBufferChannel.cpp"):
            shutil.copyfile(aosp / sf / f, root / f)
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i",
                        here / "h4-vorbis-capabilities.patch"], cwd=tmp, check=True)
        code = (root / "CCodecConfig.h").read_text()
        start = code.index("    bool missingVorbisTuning(")
        end = code.index("\n    }", start) + 6
        (out / "decision.inc").write_text(code[start:end] + "\n")
        for name in ("h4-codec-usage.cpp", "test-h4-codec-usage.cpp"):
            shutil.copyfile(here / name, out / name)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("Usage: test-h4-codec-usage.py AOSP NEW_FIXTURE_DIR")
    prepare(*(Path(p).absolute() for p in sys.argv[1:]))
