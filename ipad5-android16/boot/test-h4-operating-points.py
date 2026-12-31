"""Negative controls for the pinned native H4 device tree, on temporary copies."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

here = Path(__file__).resolve().parent
audit = runpy.run_path(str(here / "audit-h4-package.py"))
cases = (
    ("/", "j72t-vm-policy-khz", "u", ["2500000"], "Expected native"),
    ("/cpus/cpu@1", "performance-domains", "u", ["99"], "Wrong CPU table"),
    ("/cpus/cpu@1", "status", "s", ["disabled"], "Disabled hardware"),
    ("/cpus/cpu@0", "operating-points-v2", "u", ["15"], "Wrong CPU table"),
    ("/opp-table/opp07", "opp-hz", "u", ["0", "2500000000"], "Wrong operating point"),
    ("/opp-table-gpu/opp3", "opp-level", "u", ["4"], "Wrong operating point"),
    ("/soc/gpu@201000000", "firmware-name", "s", ["missing.bin"], "Wrong GPU"),
    ("/soc/gpu@201000000", "operating-points-v2", "u", ["2"], "Wrong GPU"),
)
audio_cases = (
    ("/sound", "simple-audio-card,name", "s", ["Virtual PCM"], "Wrong J72t ALSA"),
    ("/sound", "simple-audio-card,routing", "s", ["Speakers", "SPKOUT"], "Missing physical"),
    ("/sound", "simple-audio-card,bitclock-master", "u", ["1"], "Wrong I2S clock"),
    ("/sound", "simple-audio-card,frame-master", "u", ["1"], "Wrong I2S clock"),
    ("/sound/simple-audio-card,cpu", "sound-dai", "u", ["1"], "Wrong audio link cpu"),
    ("/sound/simple-audio-card,codec", "sound-dai", "u", ["1"], "Wrong audio link codec"),
    ("/soc/spi@20a084000/audio-codec@0", "compatible", "s", ["test"], "Missing J72t audio"),
    ("/soc/mca@20a0a0000", "status", "s", ["disabled"], "Missing J72t audio"),
    ("/soc/spi@20a084000/audio-codec@0", "status", "s", ["disabled"], "Disabled audio endpoint"),
    ("/sound", "status", "s", ["disabled"], "Disabled audio endpoint"),
)


def verify(template):
    source = template.read_bytes()
    if audit["d"]["sha"](source) != runpy.run_path(str(here / "check-ram-boot.py"))["DEV_DTB"]:
        raise ValueError("Expected original J72t device tree")
    with tempfile.TemporaryDirectory() as folder:
        blob = Path(folder) / "test.dtb"
        blob.write_bytes(source)
        for check, changes in ((audit["check_operating_points"], cases), (audit["check_audio_board"], audio_cases)):
            blob.write_bytes(source)
            check(blob)
            for node, field, fmt, values, expected in changes:
                blob.write_bytes(source)
                subprocess.run(["fdtput", "-t", fmt, blob, node, field, *values], check=True)
                try:
                    check(blob)
                except ValueError as exc:
                    if not str(exc).startswith(expected):
                        raise
                else:
                    raise AssertionError(f"Accepted {node} {field}")
    if template.read_bytes() != source:
        raise ValueError("Template changed")
    print("PASS native CPU and GPU negative controls", len(cases))
    print("PASS native audio negative controls", len(audio_cases))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Expected H4_LAUNCH_PACKAGE/trial/s8003-j72t.dtb")
    verify(Path(sys.argv[1]))
