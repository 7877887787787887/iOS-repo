"""Keep a verified, private H4 cold-boot fixture on tmpfs. No running guest state."""
from concurrent.futures import ThreadPoolExecutor
import errno
import runpy
import sys
import hashlib
import json
import mmap
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile

FILES = ("Image", "guest.gz", "args", "disk1", "preview-enabled", "adbe-preview", "preparation.log")
ROOT = Path("/dev/shm")


def digest(path):
    info = path.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o277:
        raise ValueError("Expected private read-only file " + path.name)
    with path.open("rb", buffering=0) as stream:
        if path.name != "disk1":
            return hashlib.file_digest(stream, "sha256").hexdigest()
        # Include the exact sparse layout. Hash every allocated byte, both
        # GPT copies and the entire populated volume without reading 120 GiB of holes.
        h = hashlib.sha256(info.st_size.to_bytes(8, "big"))
        offset = 0
        while offset < info.st_size:
            try:
                start = stream.seek(offset, os.SEEK_DATA)
            except OSError as exc:
                if exc.errno != errno.ENXIO:
                    raise
                break
            end = stream.seek(start, os.SEEK_HOLE)
            if not offset <= start < end <= info.st_size:
                raise ValueError("Invalid sparse extent")
            h.update(start.to_bytes(8, "big") + end.to_bytes(8, "big"))
            # Map only this allocated extent. Padding before a non-aligned
            # start must never become part of the sparse format.
            base = start - start % mmap.ALLOCATIONGRANULARITY
            with mmap.mmap(stream.fileno(), end - base, access=mmap.ACCESS_READ, offset=base) as area:
                with memoryview(area)[start - base:] as payload:
                    h.update(payload)
            offset = end
        return h.hexdigest()


def identity(folder):
    excluded = {"J72T_VM_LAUNCH_START", "J72T_VM_H4_CHECK", "J72T_VM_PREPARED"}
    config = {k: v for k, v in os.environ.items()
              if k.startswith("J72T_VM_") and k not in excluded}
    data = {name: digest(folder / name) for name in FILES}
    src = Path(__file__).resolve().parent
    scripts = {name: hashlib.sha256((src / name).read_bytes()).hexdigest() for name in
               ("test-staged-nvme.sh", "staged-software-display.py", "prepared-h4.py")}
    return hashlib.sha256(json.dumps([data, config, scripts], sort_keys=True).encode()).hexdigest()


def prepare(work, root=ROOT):
    temp = Path(tempfile.mkdtemp(prefix="h4-build-", dir=root))
    try:
        for name in FILES:
            if not stat.S_ISREG((work / name).lstat().st_mode):
                raise ValueError("Invalid boot file")
            os.link(work / name, temp / name)
            (temp / name).chmod(0o400)
        token = identity(temp)
        target = root / ("h4-boot-" + token)
        if target.exists():
            raise FileExistsError(target)
        temp.rename(target)
        return token
    finally:
        if temp.exists():
            shutil.rmtree(temp)


def attach(work, token, root=ROOT):
    if not re.fullmatch("[a-f0-9]{64}", token):
        raise ValueError("Expected the digest printed by preparation")
    folder = root / ("h4-boot-" + token)
    info = folder.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise ValueError("Unsafe prepared directory")
    for name in FILES:
        os.link(folder / name, work / name, follow_symlinks=False)
    if identity(work) != token:
        raise ValueError("Changed boot files or launch configuration")


def verify_pair(work, token, archive, root=ROOT, pin=None):
    # The immutable fixture has no dependency on the archive's contents.
    # Join both checks before returning control to the launcher.
    verifier = runpy.run_path(str(Path(__file__).with_name("verify-h4-archive.py")))
    with ThreadPoolExecutor(max_workers=1) as pool:
        check = pool.submit(verifier["verify"], archive, verifier["PIN"] if pin is None else pin)
        attach(work, token, root)
        return check.result()


if __name__ == "__main__":
    work = Path.cwd()
    if work.parent != ROOT or not work.name.startswith("j72t-staged-"):
        raise SystemExit("Expected a temporary H4 work directory")
    mode = os.environ["J72T_VM_PREPARED"]
    if mode == "create":
        print("Prepared H4 digest", prepare(work))
    else:
        archive, = sys.argv[1:]
        verify_pair(work, mode, Path(archive).resolve(strict=True))
        print("SHA256SUMS: OK")
        print("Verified H4 digest", mode)
