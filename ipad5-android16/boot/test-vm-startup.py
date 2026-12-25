"""Check the archived VM inputs and generate both guest scripts without starting QEMU."""
import argparse
import gzip
import hashlib
from pathlib import Path
import runpy
import subprocess
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
entries = runpy.run_path(str(HERE / "bind-export.py"))["entries"]
VM_FILES = {
    "Image": "8f4b35c13cb29a4141ba1360796276a85b874d7ca87959f0c865ea4d600b3313",
    "vm-vendor.img": "d91efc793f3c301b54b7153c2cb744092a8783fe48d1076f1c43211ebfcdfae9",
    "vm-surfaceflinger": "9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765",
}


def verify_vm_archive(path):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != set(VM_FILES) | {"SHA256SUMS", "README.txt"}:
            raise ValueError("Unexpected or duplicate VM inputs")
        for name, expected in VM_FILES.items():
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"VM input mismatch: {name}")
        manifest = "".join(f"{digest}  {name}\n" for name, digest in VM_FILES.items())
        if archive.read("SHA256SUMS") != manifest.encode("ascii"):
            raise ValueError("Unexpected VM input manifest")
        audio = runpy.run_path(str(HERE / "stage-vm-audio.py"))
        vendor = archive.read("vm-vendor.img")
        silent = audio["transform"](vendor)
        restored = silent.replace(b'address="qemu-speaker"', b'address="j72s-speaker"')
        restored = restored.replace(b'address="qemu-mic"', b'address="j72s-mic"')
        if restored != vendor or silent == vendor:
            raise ValueError("Audio staging changed other vendor bytes")
        for invalid in (silent, vendor[:-1]):
            try:
                audio["transform"](invalid)
            except ValueError:
                continue
            raise ValueError("Unexpected VM audio input accepted")
        print("Verified isolated VM audio edits and rejected repeated or truncated inputs")
    print("Verified VM kernel, vendor image, SurfaceFlinger and manifest")


def verify_archive(path):
    launcher = (HERE / "run-j72t-vm.sh").read_text()
    engine = (HERE / "stage-vm-surfaceflinger.sh").read_text()
    with zipfile.ZipFile(path) as archive:
        initrd = archive.read("bound/initrd")
        with archive.open("pair/system.img") as stream:
            system_sha = hashlib.file_digest(stream, "sha256").hexdigest()
        if f"startup_sha={system_sha}" not in engine.splitlines():
            raise ValueError("Wrong startup system image")
        if hashlib.sha256(initrd).hexdigest() + "  ../bound.initrd" not in launcher:
            raise ValueError("Wrong startup ramdisk")
        modes = {}
        files, _ = entries(gzip.decompress(initrd), modes)
        if files["init"] != archive.read("pair/init") or modes["init"] != 0o100755:
            raise ValueError("First-stage init mismatch")
    for name in ("debug_ramdisk", "second_stage_resources", "backing", "volatile"):
        if modes[name] not in (0o40755, 0o40700):
            raise ValueError("Missing mount directory " + name)
    for name in ("fstab.j72t", "restore-volatile", "j72t-preinit"):
        parent = HERE.parent / "j72t-ui-product" if name == "fstab.j72t" else HERE
        if files[name] != (parent / name).read_bytes():
            raise ValueError("Archived startup file differs from source: " + name)
    if not files["images.sha256"].startswith((system_sha + "  system.img\n").encode()):
        raise ValueError("Ramdisk does not refer to this system")
    print("Verified archived system, bound initrd, first-stage init, mount directories and startup files")
    return files["j72t-preinit"]


def test_init(shell, preinit):
    def generate(data, folder, expected):
        with tempfile.TemporaryDirectory() as directory:
            work = Path(directory)
            (work / "j72t-preinit").write_bytes(data)
            result = subprocess.run([shell, str(HERE / "make-vm-init.sh"), folder], cwd=work,
                                    stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            if (result.returncode == 0) != expected:
                raise RuntimeError(f"Unexpected VM init result for {folder}: {result.stderr!r}")
            if expected:
                script = (work / "vm-init").read_bytes()
                tail = data[data.index(b"\ncd /backing\n") + 1:]
                if not script.endswith(tail.replace(b"umount /dev", b"umount -l /dev")):
                    raise ValueError("Guest mount sequence changed")
                subprocess.run([shell, "-n", "vm-init"], cwd=work, check=True)

    plain, paired = "j72t-android", "j72t-android-paired"
    fixture = preinit.replace(plain.encode(), paired.encode())
    generate(preinit, plain, True)
    generate(fixture, paired, True)
    generate(preinit, paired, False)
    generate(fixture, plain, False)
    generate(preinit.replace(b"losetup -r", b"losetup"), plain, False)
    generate(preinit.replace(b"sha256sum -c", b"sha256sum"), plain, False)
    generate(preinit.replace(b"exec /init", b"insmod /storage/nvme.ko\nexec /init"), plain, False)
    print("Two directory layouts accepted, five incompatible init scripts rejected")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, help="Private J72t startup ZIP for a full input check")
    parser.add_argument("--vm-archive", type=Path, help="Private J72t VM inputs ZIP")
    parser.add_argument("--shell", default="bash", help="Bash executable")
    args = parser.parse_args()
    if args.vm_archive:
        verify_vm_archive(args.vm_archive)
    test_init(args.shell, verify_archive(args.archive) if args.archive else (HERE / "j72t-preinit").read_bytes())
