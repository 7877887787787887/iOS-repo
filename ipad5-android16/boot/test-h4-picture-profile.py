"""Exercise the paired configure branch and profile lookup guard without a live service."""
from pathlib import Path
import hashlib
import os
import re
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
rel = Path("frameworks/av/media/libstagefright")


def fixture(source, header, patched, video=False):
    # Run the source up to the service lookup, substituting a counter for IPC.
    enum = re.search(r"enum Domain \{[^}]+\};", header)[0]
    start = source.index("    if (!(msg->contains(KEY_PICTURE_PROFILE_HANDLE)")
    guard = source[start:source.index("    sp<IMediaQualityManager> mediaQualityMgr =", start)]
    start = source.index("    if (android::media::tv::flags::apply_picture_profiles()) {",
                         source.index('ScopedTrace trace(ATRACE_TAG, "MediaCodec::configure#native");'))
    branch = source[start:source.index("\n    }", start) + 6]
    return f"""
{enum}
namespace android::media::tv::flags {{
bool enabled;
bool apply_picture_profiles() {{ return enabled; }}
}}
enum {{ KEY_PICTURE_PROFILE_HANDLE = 1, KEY_PICTURE_PROFILE_ID = 2 }};
struct Format {{
    unsigned fields;
    bool contains(unsigned key) const {{ return fields & key; }}
}};
static unsigned calls;
static void updatePictureProfile(const Format* msg, bool applyDefaultProfile) {{
{guard}
    ++calls;
}}
static void configure(const Format* format, Domain mDomain, const void* surface, unsigned flags) {{
    (void)mDomain;
    (void)surface;
    (void)flags;
{branch}
}}
int main() {{
    for (int display = 0; display < {2 if video else 1}; ++display)
    for (unsigned flags = 0; flags < {16 if video else 1}; ++flags)
    for (int d = 0; d <= 3; ++d) {{
        for (unsigned f = 0; f < 4; ++f) {{
            for (unsigned enabled = 0; enabled < 2; ++enabled) {{
                android::media::tv::flags::enabled = enabled;
                Format fmt{{f}};
                calls = 0;
                configure(&fmt, static_cast<Domain>(d), display ? &fmt : nullptr, flags);
                bool raw = {int(video)} && d == DOMAIN_VIDEO && !display && !flags;
                bool skip = {int(patched)} && (d == DOMAIN_AUDIO || raw) && !f;
                if (calls != (enabled && !skip)) return 1;
            }}
        }}
    }}
    return 0;
}}
"""


def test(aosp, out, video=False):
    src = (aosp / rel / "MediaCodec.cpp").read_bytes()
    if hashlib.sha256(src).hexdigest() != "06a686e91e5d56140b23e13a452c5ab4ec7775fb683664aec6fc2517110e69ee":
        raise ValueError("Expected paired AOSP MediaCodec.cpp")
    header = (aosp / rel / "include/media/stagefright/MediaCodec.h").read_text()
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        p = root / rel / "MediaCodec.cpp"
        p.parent.mkdir(parents=True)
        p.write_bytes(src)
        subprocess.run(["patch", "--batch", "--fuzz=0", "-p1", "-i", here / ("h4-video-picture-profile.patch" if video else "h4-audio-picture-profile.patch")],
                       cwd=root, check=True)
        out.mkdir(mode=0o700)
        for name, body in (("original", src.decode()), ("patched", p.read_text())):
            cpp = out / (name + ".cpp")
            cpp.write_text(fixture(body, header, name == "patched", video))
            subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", cpp, "-o", root / name],
                           check=True)
            subprocess.run([root / name], check=True)
            print(name, "passed", 1024 if video else 32, "lookup decisions")


if __name__ == "__main__":
    os.umask(0o077)
    video = sys.argv[1:2] == ["--video"]
    if video:
        del sys.argv[1]
    if len(sys.argv) != 3:
        sys.exit("Usage: test-h4-picture-profile.py [--video] AOSP NEW_FIXTURE_DIR")
    test(*(Path(p).resolve() for p in sys.argv[1:]), video=video)
