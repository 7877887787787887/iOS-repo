"""Verify the private S8003 cold-trial kernel firmware without printing any blobs."""
import argparse
import gzip
import struct
from pathlib import Path


def names():
    stem = "brcm/brcmfmac4355-pcie.apple,fearb"
    expected = {"regulatory.db", "regulatory.db.p7s", "brcm/BCM.apple,j72t.hcd"}
    expected.update("apple/" + name for name in (
        "aop-ipad6f-ext.bin", "aop-ipad6f.bin", "gfx-s8003.bin", "j72t-fwstart.z2fw",
        "s8000-smartio.bin", "vxd-deva.bin"))
    expected.update(stem + ext for ext in (".bin", ".clm_blob", ".txcap_blob"))
    expected.update(stem + "-YSBU-" + board + ".txt" for board in (
        "m-1.1", "m-2.1", "m-2.3", "m-3.1", "u-1.1", "u-2.1", "u-3.1", "u-3.3", "u-4.1"))
    return sorted(expected)


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def inputs(root):
    paths = list(root.rglob("*"))
    require(not root.is_symlink() and all(not p.is_symlink() for p in paths), "Linked input")
    require({p.relative_to(root).as_posix() for p in paths} ==
            set(names()) | {"apple", "brcm", "regulatory.db.LICENSE"}, "Unexpected firmware inventory")
    data = {}
    for name in names():
        path = root / name
        require(path.is_file() and 0 < path.stat().st_size < 1024 * 1024, "Invalid firmware file")
        data[name] = path.read_bytes()
    return data


def verify(data, image, symbols):
    base = symbols["_text"]
    start = symbols["__start_builtin_fw"] - base
    end = symbols["__end_builtin_fw"] - base
    require(0 <= start < end <= len(image) and end - start == len(data) * 24, "Bad firmware table")
    seen = set()
    for row in range(start, end, 24):
        key, buf, size = struct.unpack_from("<QQQ", image, row)
        key -= base
        buf -= base
        require(0 <= key < len(image) and 0 <= buf < buf + size <= len(image), "Bad firmware pointer")
        nul = image.find(b"\0", key, key + 180)
        require(nul > key, "Missing firmware name terminator")
        name = image[key:nul].decode("ascii")
        require(name in data and name not in seen, "Unexpected or duplicate firmware name")
        require(image[buf:buf+size] == data[name], f"Firmware mismatch at {name}")
        seen.add(name)
    require(seen == set(data), "Missing firmware")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("firmware", type=Path)
    parser.add_argument("build", type=Path, nargs="?")
    args = parser.parse_args()
    data = inputs(args.firmware)
    if not args.build:
        print(" ".join(data))
    else:
        boot = args.build / "arch/arm64/boot"
        image = gzip.decompress((boot / "Image.gz").read_bytes())
        require(image == (boot / "Image").read_bytes(), "Image compression mismatch")
        symbols = {parts[2]: int(parts[0], 16) for line in (args.build / "System.map").read_text().splitlines()
                   if len(parts := line.split()) == 3 and parts[2] in {"_text", "__start_builtin_fw", "__end_builtin_fw"}}
        verify(data, image, symbols)
        print(f"Verified {len(data)} embedded files, {sum(map(len, data.values()))} bytes")
