"""Pair local ADBE buffers with Skia's BGRA hardware-buffer mapping on the J72t."""
import hashlib
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile

here = Path(__file__).parent
base = runpy.run_path(str(here / "responsive-images.py"))
check, sha, update = base["check"], base["digest"], base["update"]
service = runpy.run_path(str(here / "bind-service.py"))["SERVICE"]
# Keep the real ADBE composer and panel driver. Neither the VM's VKMS
# module nor its virtio allocator or vendor image belongs on the iPad.
ENGINE = "9d703d3846e8ec4f541b119265ae4f1c42fa6c814ddea78bb2381e0286079765"
ALLOC = "56d08ffbb9427607b9da0586e6e608f5cda6abe6ea918780d2f1fd54d9e555cd"
ORIG_ENGINE = "d0c262ebc44432152067185fa51f5828f4211fcb1231ce5a6d7c104bd2f42714"
ORIG_ALLOC = "0c50872d79cde53217ab7d2f3bf4b7e727d0a54b232e06ee69838a1281ec71b0"


def inspect(data, temp):
    temp.write_bytes(data)
    result = subprocess.run(["readelf", "-Whld", temp], capture_output=True, text=True, check=True,
                            env={**os.environ, "LC_ALL": "C"}).stdout
    segments = [s.split() for s in result.splitlines() if s.strip().startswith("LOAD ")]
    check(data[:6] == b"\x7fELF\x02\x01" and int.from_bytes(data[18:20], "little") == 183
          and len(segments) >= 3 and all(int(s[-1], 16) >= 16384 for s in segments),
          "Expected 16 KiB compatible ARM64 ELF")
    return [s.split("(", 1)[1] for s in result.splitlines() if "(NEEDED)" in s or "(SONAME)" in s]


def replace(old, candidate, pin, tmp):
    check(candidate.is_file() and not candidate.is_symlink(), "Regular renderer input required")
    data = candidate.read_bytes()
    check(hashlib.sha256(data).hexdigest() == pin, "Unreviewed renderer")
    deps = inspect(old, tmp / "old")
    check(deps and deps == inspect(data, tmp / "new"), "Renderer dependencies changed")
    if pin == ALLOC:
        check(b"vendor.minigbm.debug" not in data and b"drmDropMaster" in data,
              "Wrong allocator behavior")
    return data


def create(pair, engine, allocator, output):
    check(not output.exists() and not output.is_symlink(), "New output required")
    with tempfile.TemporaryDirectory(dir=output.parent) as scratch:
        tmp = Path(scratch)
        root = tmp / "pair"
        root.mkdir(mode=0o700)
        for name, pin in service.items():
            src, dst = pair / name, root / name
            check(src.is_file() and not src.is_symlink(), "Expected a regular service image")
            shutil.copyfile(src, dst)
            check(sha(dst) == pin, "Wrong J72t service pair")
        update(root / "system.img", "/system/bin/surfaceflinger", "surfaceflinger_exec", ORIG_ENGINE,
               lambda old: replace(old, engine, ENGINE, tmp), mode="0755")
        update(root / "vendor.img", "/lib64/libminigbm_gralloc.so", "same_process_hal_file", ORIG_ALLOC,
               lambda old: replace(old, allocator, ALLOC, tmp))
        for name in service:
            print(name, sha(root / name), flush=True)
        root.rename(output)


if __name__ == "__main__":
    os.umask(0o077)
    if len(sys.argv) != 5:
        raise SystemExit("Expected SERVICE_PAIR BGRA_SURFACEFLINGER LOCAL_ALLOCATOR NEW_PAIR")
    create(*(Path(p).absolute() for p in sys.argv[1:]))
