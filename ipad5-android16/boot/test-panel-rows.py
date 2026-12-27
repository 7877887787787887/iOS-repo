"""Check the actual ARM64 initrd renderer without touching any display device."""
import argparse
import gzip
from pathlib import Path
import runpy
import subprocess
import tempfile

def test(initrd, emulator):
    parse = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))["entries"]
    files, _ = parse(gzip.decompress(initrd.read_bytes()), {}, {})
    script = files["j72t-preinit"]
    rows = script[script.index(b"panel_rows()"):script.index(b"panel_status()")]
    with tempfile.TemporaryDirectory() as tmp:
        bb = Path(tmp) / "busybox"
        bb.write_bytes(files["bin/busybox"])
        bb.chmod(0o700)
        stages = ("recovery-check recovery-armed storage-drivers waiting-for-nvme "
                  "storage-protection filesystem-check image-check image-mounts "
                  "temporary-storage first-stage-init").split()
        if b"progress preinit-cleanup\n" in script:
            stages[-1] = "preinit-cleanup"
        for step, name in enumerate(stages, 1):
            for prefix, color in (("", b"\xd9\xe8\x40\xff"), ("failed-", b"HH\xff\xff")):
                command = rows + b'\npanel_rows "$1"\n'
                raw = subprocess.check_output([emulator, bb, "sh", "-c", command, "sh", prefix + name],
                                              timeout=5)
                line = b" " * 1152 + (color * 80 + b" " * 64) * step
                line += (b"P" * 320 + b" " * 64) * (10 - step) + b" " * 1152
                if len(line) != 6144 or raw != line * 48:
                    raise ValueError("Bad panel output at " + prefix + name)
    print("PASS 20 ARM64 BusyBox checkpoint patterns, 6144-byte stride, 48 rows")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("initrd", type=Path)
    parser.add_argument("--emulator", default="qemu-aarch64")
    args = parser.parse_args()
    test(args.initrd, args.emulator)
