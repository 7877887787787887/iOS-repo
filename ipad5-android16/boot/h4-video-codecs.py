"""Paired surface-aware MediaCodec and HEVC resource guards for the isolated H4 guest."""
from pathlib import Path
import os
import runpy
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
codec = runpy.run_path(str(here / "h4-codec-usage.py"))
media, art = codec["media"], codec["art"]
check, sha = art["check"], codec["sha"]
MEDIA = "3141550383e32929d7cdce4b222c21f7ae986f28ff165cb6570ed0bd5d48e3dc"
CODEC = "b1f91310bc3d8a2d55ef16359cd9cb4e6da374c40285dc46c90e07c880c08878"
INTERMEDIATE = "81d831bfc44a0fb95fe1797a85b31cd75fed8ef6995d4289008f459e3fecb861"
SYSTEM = "76fc8f8f05623ce800b0edec7a53d5ddc0804e7c4f0d2103e3846ca146f30bab"


def build(image, aosp, output):
    check(not os.path.lexists(output) and art["digest"](image) == art["SYSTEM"],
          "Expected original H4 and new output directory")

    def extract(module):
        return subprocess.check_output(["debugfs", "-R", "cat " + module["LIB"], image])

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        profile = media["link"](extract(media), *media["compile_profile"](aosp, root, True), video=True)
        plugin = codec["link"](extract(codec), codec["compile_guard"](aosp, root, True))
    check(sha(profile) == MEDIA and sha(plugin) == CODEC, "Unexpected video library pair")
    output.mkdir(mode=0o700)
    for filename, data in (("media.so", profile), ("codec.so", plugin)):
        with (output / filename).open("xb") as f:
            f.write(data)
        print(sha(data), filename)


def stage(image, folder):
    clock = runpy.run_path(str(here / "h4-clock-canvas.py"))
    art["check_copy"](image, clock["COMBINED"])
    check(folder.is_absolute() and folder.is_dir() and not folder.is_symlink(), "Expected video pair")

    def read(name, size, pin):
        path = folder / name
        check(path.is_file() and not path.is_symlink() and path.stat().st_size == size,
              "Expected regular video library")
        data = path.read_bytes()
        check(sha(data) == pin, "Wrong video library")
        return data

    profile = read("media.so", 2079968, MEDIA)
    plugin = read("codec.so", 910072, CODEC)
    for module, data, expected in ((media, profile, INTERMEDIATE), (codec, plugin, SYSTEM)):
        art["images"]["update"](image, module["LIB"], "system_lib_file", module["OLD"], lambda _: data)
        check(art["digest"](image) == expected, "Unexpected video image")
    print("VM MediaCodec audio profile library verified")
    print("VM Codec2 Vorbis capability library verified")
    print("VM HEVC resource and surface policy verified")
    return SYSTEM


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        sys.exit("Usage: h4-video-codecs.py H4_SYSTEM_IMG AOSP NEW_PAIR_DIR")
    build(*(Path(p).absolute() for p in sys.argv[1:]))
