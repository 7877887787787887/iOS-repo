"""Independently verify the original HEVC sample in H4VideoProbe with FFmpeg."""
import base64
from pathlib import Path
import re
import subprocess

source = Path(__file__).with_name("H4VideoProbe.java").read_text()
region = source[source.index("static final String HEAD"):source.index("private static void check")]
header, *frames = [base64.b64decode(s, validate=True)
                   for s in re.findall(r'"([A-Za-z0-9+/=]+)"', region)]
if len(frames) != 3 or any(not f.startswith(b"\0\0\0\1\x28") for f in frames):
    raise ValueError("Expected three independent HEVC IDRs")
data = subprocess.check_output([
    "ffmpeg", "-nostdin", "-v", "error", "-xerror", "-threads", "1", "-f", "hevc", "-i", "-",
    "-pix_fmt", "yuv420p", "-f", "rawvideo", "-"
], input=header + b"".join(frames), timeout=15)
expected = b"".join(bytes([y])*4096 + bytes([96])*1024 + bytes([160])*1024 for y in (32, 128, 224))
if data != expected:
    raise ValueError("Unexpected HEVC test frame data")
print("FFmpeg verified 3 HEVC frames and 18432 samples")
