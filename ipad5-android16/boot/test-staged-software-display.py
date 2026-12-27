"""Check that virtual graphics cannot change the supplied native image."""
import argparse
import os
from pathlib import Path
import runpy
import shutil
import tempfile

display = runpy.run_path(str(Path(__file__).with_name("staged-software-display.py")))


def exercise(original, donor, manifest):
    prepare, digest = display["prepare"], display["digest"]
    original_digest = digest(original.read_bytes())
    start = Path.cwd()

    def reject(path, source, reason):
        try:
            prepare(path, source, manifest)
        except ValueError as error:
            if reason in str(error):
                return
            raise
        raise AssertionError(reason)

    with tempfile.TemporaryDirectory(dir="/dev/shm", prefix="j72t-staged-") as tmp:
        try:
            os.chdir(tmp)
            path = Path("fs/trial/vendor.img")
            path.parent.mkdir(parents=True)
            reject(original, donor, "disposable guest")
            path.symlink_to(original)
            reject(path, donor, "symlink")
            path.unlink()
            shutil.copyfile(original, path)
            os.link(path, "alias")
            reject(path, donor, "disposable guest")
            Path("alias").unlink()
            reject(path, original, "VM donor")
            result = prepare(path, donor, manifest)
            expected = manifest.replace(original_digest.encode(), digest(path.read_bytes()).encode())
            if result != expected or result == manifest or digest(original.read_bytes()) != original_digest:
                raise AssertionError("Digest separation failed")
            reject(path, donor, "native vendor")
        finally:
            os.chdir(start)
    print("PASS isolated VM vendor and manifest, unmodified original, five negative controls")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("original", "donor", "manifest"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    exercise(args.original.resolve(), args.donor.resolve(), args.manifest.read_bytes())
