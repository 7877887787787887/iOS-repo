"""Low-frame-rate startup experiment for the verified disposable VM only."""
import hashlib
import io
from pathlib import Path
import stat
import struct
import subprocess
import tempfile
import zipfile
import zlib


def animation(fps):
    if fps not in (2, 4):
        raise ValueError('Expected 2 or 4 fps')
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        def add(name, data):
            archive.writestr(zipfile.ZipInfo(name), data)
        add("desc.txt", f"384 128 {fps}\np 0 0 part0\n".encode())
        for frame in range(8):
            dots = bytearray(384 * 128 * 3)
            for n in range(8):
                color = (b"\x81\xf4\xff", b"\x42\xb0\xf2", b"\x32\x60\xae", b"\x18\x29\x47")[min(3, (frame - n) % 8)]
                for y in range(-12, 13):
                    for x in range(-12, 13):
                        if x*x + y*y <= 144:
                            i = ((64+y)*384 + 38 + n*44 + x)*3
                            dots[i:i+3] = color
            rows = b"".join(b"\0" + dots[k:k+1152] for k in range(0, len(dots), 1152))
            header = struct.pack(">IIBBBBB", 384, 128, 8, 2, 0, 0, 0)
            add(f"part0/{frame:03}.png", b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return out.getvalue()


def install(image, digest, fps, *, compiled=False, packaged=False):
    expected = ("43135363e7a45cd06dc9f3011bee341c82e2bc3a443b15bebff8d0e6efb5b04d" if compiled else
                "3c459f3eb1bc7a524fd37ca66576e477da4f6ba286bca03d2b026f2bc7988e3b")
    if packaged:
        expected = "ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969"
    work = Path.cwd()
    if not (work.parent == Path("/dev/shm") and work.name.startswith("j72t-staged-")
            and image.resolve().parent.parent == work / "fs" and image.name == "system.img"
            and image.is_file() and not image.is_symlink() and image.stat().st_nlink == 1
            and digest(image) == expected):
        raise ValueError("Expected verified VM system copy")
    target = "/product/media/bootanimation.zip"
    data = animation(fps)
    image = image.resolve()
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        def cmd(*args, stdin=None):
            return subprocess.run(["debugfs", *args, image], cwd=tmp, check=True, input=stdin,
                                  capture_output=True).stdout
        if cmd("-R", "stat " + target):
            raise ValueError("Unexpected existing animation")
        label = b"u:object_r:system_file:s0\0"
        (Path(tmp)/"animation").write_bytes(data)
        (Path(tmp)/"label").write_bytes(label)
        lines = ["set_current_time @1798420000", f"write animation {target}",
                 f"sif {target} mode 0100644", f"sif {target} uid 0", f"sif {target} gid 0",
                 f"ea_set -f label {target} security.selinux"]
        mode = stat.S_IMODE(image.stat().st_mode)
        image.chmod(0o600)
        try:
            cmd("-w", "-f", "-", stdin=("\n".join(lines) + "\n").encode())
        finally:
            image.chmod(mode)
        cmd("-R", f"ea_get -f stored {target} security.selinux")
        if (cmd("-R", "cat " + target) != data or (Path(tmp)/"stored").read_bytes() != label
                or b"Type: regular    Mode:  0644" not in cmd("-R", "stat " + target)):
            raise ValueError("VM animation readback failed")
    print(f"VM only: {fps} fps boot dots", hashlib.sha256(data).hexdigest())
    return digest(image)
