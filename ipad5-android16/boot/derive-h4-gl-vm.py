"""Prepare the optional inline SkiaGL test for the exact private 613 VM.

The base disk is read-only. Only a new single-cluster overlay and a new
guest initramfs are written. Keep the original VM backing chain in place.
"""
import gzip
import hashlib
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import zlib


DISK = "9a79a1b01747d361f1d2c2d9c9cfc977852fd7087b0923e7ae4d751146633f12"
INITRD = "f4b0789177286398e0f687ff3e57a7b15527918356cc3fc9474761f37a2fde08"
SYSTEM = b"0650cc77e6f1903edae6e28bb2897c0a520ec9d7029544ebe606cfd6f1c88cca"
INLINE = b"3e0bdc57d11e1c2c95e53929559a08ab9751c14e0045d01e5604b025e0a5532b"
ORIGINAL = "8dcbba005f7803ae770e8f180eda732a88036264735e2e1b1273a10cd97452aa"
CHANGED = "f49eb14ec950c4b229c5b8dc2e888d460ca8976cef23f87e39380673089ad569"
# Derived with debugfs bmap for system/build.prop inside inode 13 of the
# virtual stage. Both the input and output clusters are pinned to this VM.
POSITION = 94799872 * 512 + 324111548
SIZE = 65536
OFFSET = POSITION // SIZE * SIZE


def digest(data):
    return hashlib.sha256(data).hexdigest()


def inline_gl(data):
    if len(data) != SIZE or digest(data) != ORIGINAL:
        raise ValueError("Unexpected VM property cluster")
    key = b"debug.renderengine.backend=skiagl"
    if data.count(key + b"threaded\n") != 1 or data.index(key) + len(key) != POSITION % SIZE:
        raise ValueError("Unexpected compositor setting")
    # Empty lines preserve the file size, block layout and SELinux label.
    result = data.replace(key + b"threaded\n", key + b"\n" * 9)
    if digest(result) != CHANGED:
        raise ValueError("Incorrect inline SkiaGL profile")
    return result


def cluster(disk, tmp):
    spec = (f"driver=raw,offset={OFFSET},size={SIZE},file.driver=qcow2,"
            "file.file.driver=file,file.file.filename=" + str(disk).replace(",", ",,"))
    dest = tmp / "block"
    subprocess.run(["qemu-img", "convert", "--image-opts", spec, "-O", "raw", dest], check=True)
    return dest.read_bytes()


def derive(base, timing_module, output):
    disk = base / "disk1.qcow2"
    guest = base / "guest.gz"
    for file, pin in ((disk, DISK), (guest, INITRD)):
        if (not file.is_file() or file.is_symlink() or file.stat().st_uid != os.getuid()
                or file.stat().st_size > 32 << 20 or digest(file.read_bytes()) != pin):
            raise ValueError("Expected the private 613 VM " + file.name)
    if os.path.lexists(output):
        raise FileExistsError(output)
    module = runpy.run_path(str(Path(__file__).with_name("derive-h4-panel.py")))
    if digest(timing_module.read_bytes()) != module["TIMED_PANEL"]:
        raise ValueError("Expected the timed H4 VM module")
    os.environ["J72T_VM_PANEL_TIMING"] = "1"
    os.environ.pop("J72T_VM_PREFETCH", None)
    timed = module["replace_driver"](guest.read_bytes(), timing_module.read_bytes())
    stream = zlib.decompressobj(31)
    stream.decompress(timed)
    raw = gzip.decompress(stream.unused_data)
    if raw.count(SYSTEM) != 2 or raw.count(SYSTEM + b"  system.img\n") != 2:
        raise ValueError("Unexpected VM initramfs image bindings")
    new = timed[:-len(stream.unused_data)] + gzip.compress(raw.replace(SYSTEM, INLINE), 6, mtime=0)
    with tempfile.TemporaryDirectory(dir=output.parent) as work:
        tmp = Path(work)
        data = inline_gl(cluster(disk, tmp))
        output.mkdir(mode=0o700)
        target = output / "disk1.qcow2"
        delta = tmp / "delta"
        with delta.open("xb") as f:
            f.truncate(120 << 30)
            f.seek(OFFSET)
            f.write(data)
        # The sparse delta is a single complete cluster. Attach its original
        # backing only to the fresh overlay, then read back the merged block.
        subprocess.run(["qemu-img", "convert", "-f", "raw", "-O", "qcow2", delta, target], check=True)
        subprocess.run(["qemu-img", "rebase", "-u", "-f", "qcow2", "-F", "qcow2",
                        "-b", disk, target], check=True)
        subprocess.run(["qemu-img", "check", target], check=True)
        if cluster(target, tmp) != data:
            raise ValueError("Wrong VM compositor readback")
        for n in range(2, 8):
            original = base / f"disk{n}"
            if not original.is_file():
                raise ValueError("Missing auxiliary VM disk")
            (output / original.name).symlink_to(original)
        with (output / "guest.gz").open("xb") as f:
            f.write(new)
    print(digest(target.read_bytes()), " disk1.qcow2")
    print(digest(new), " guest.gz")
    print("VM only. Use snapshot mode with the existing J72t H4 launch fixture.")


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 4:
        raise SystemExit("Expected VM613_DIRECTORY VKMS_TIMING_KO UNUSED_VM_OUTPUT")
    derive(*(Path(arg).absolute() for arg in sys.argv[1:]))
