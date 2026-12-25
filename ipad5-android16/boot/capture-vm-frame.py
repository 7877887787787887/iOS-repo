"""Read the current QEMU guest display through its private local QMP socket."""
import json
from pathlib import Path
import socket
import struct
import sys
import tempfile
import zlib


def chunk(kind, data):
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))


def png(ppm):
    magic, dimensions, scale, pixels = ppm.split(b"\n", 3)
    width, height = map(int, dimensions.split())
    stride = width * 3
    if (magic != b"P6" or scale != b"255" or min(width, height) < 1
            or len(pixels) != stride * height):
        raise ValueError("Invalid QEMU RGB frame")
    rows = b"".join(b"\0" + pixels[i:i+stride] for i in range(0, len(pixels), stride))
    header = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    print(width, height, "RGB byte range", min(pixels), max(pixels))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) +
            chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))


def command(stream, name, **args):
    stream.write(json.dumps(dict(execute=name, arguments=args)).encode() + b"\n")
    while True:
        reply = json.loads(stream.readline())
        if "error" in reply:
            raise RuntimeError(reply["error"])
        if "return" in reply:
            return reply["return"]


def capture(target):
    with socket.socket(socket.AF_UNIX) as sock, tempfile.TemporaryDirectory(dir=".") as tmp:
        sock.settimeout(10)
        sock.connect("control.sock")
        with sock.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Missing QMP greeting")
            command(stream, "qmp_capabilities")
            frame = Path(tmp).resolve() / "display.ppm"
            command(stream, "screendump", filename=str(frame))
            data = png(frame.read_bytes())
            with open(target, "xb") as out:
                out.write(data)


if __name__ == "__main__":
    capture(sys.argv[1])
