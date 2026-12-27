"""Test the VM range checker in a disposable directory with synthetic data."""
import hashlib
from pathlib import Path
import struct
import subprocess
import tempfile

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    code = Path(__file__).with_name("verify-vm-chunks.c").read_text()
    (root / "test.c").write_text(code.replace('"/vm-chunks"', '"vm-chunks"'))
    subprocess.run(["gcc", "-Wall", "-Wextra", "-Werror", "-O2", "test.c", "-lcrypto",
                    "-pthread", "-o", "check"], cwd=root, check=True)
    images = (root / "system.img", root / "vendor.img")
    manifest = root / "vm-chunks"
    with manifest.open("wb") as out:
        for path, size in zip(images, ((200 << 20) + 1, 65537)):
            with path.open("wb") as f:
                f.truncate(size)
            out.write(struct.pack("<Q", size))
            with path.open("rb") as f:
                while data := f.read(32 << 20):
                    out.write(hashlib.sha256(data).digest())

    def check(valid):
        result = subprocess.run(["./check"], cwd=root, capture_output=True)
        if result.returncode != (0 if valid else 1):
            raise AssertionError(result)

    check(True)
    for path in images:
        with path.open("r+b") as f:
            for pos in (0, path.stat().st_size - 1):
                for value in (1, 0):
                    f.seek(pos)
                    f.write(bytes([value]))
                    f.flush()
                    check(not value)
    data = manifest.read_bytes()
    for bad in (data[:-1], data + b"x", bytes(8) + data[8:], data[8:] + data[:8]):
        manifest.write_bytes(bad)
        check(False)
    manifest.write_bytes(data)
    images[1].unlink()
    images[1].symlink_to(images[0])
    check(False)
    print("PASS range verification, corruption in both images, malformed manifest and symlink")
