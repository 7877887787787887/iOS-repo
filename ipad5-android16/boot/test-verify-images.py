"""Run on the build host with a native verifier and disposable files."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile


def main(binary):
    with tempfile.TemporaryDirectory() as work:
        root = Path(work)
        system, vendor = root / "system.img", root / "vendor.img"
        system.write_bytes(b"s" * (256 * 1024 + 1))
        vendor.write_bytes(b"vendor")
        manifest = root / "images.sha256"
        rows = [f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n".encode()
                for p in (system, vendor)]

        def check(expected):
            result = subprocess.run([binary, manifest], cwd=root, capture_output=True, timeout=5)
            if result.returncode != expected:
                raise RuntimeError((expected, result.returncode, result.stderr))

        correct = b"".join(rows)
        for malformed in (correct[:-1], correct + b"x", rows[0] * 2, rows[1] + rows[0],
                          correct.replace(b"system.img", b"../bad.img")):
            manifest.write_bytes(malformed)
            check(2)
        manifest.write_bytes(correct)
        check(0)
        for path in (system, vendor):
            original = path.read_bytes()
            path.write_bytes(original[:-1] + b"x")
            check(1)
            path.write_bytes(b"")
            check(1)
            path.unlink()
            check(1)
            target = root / "copy"
            target.write_bytes(original)
            path.symlink_to(target)
            check(1)
            path.unlink()
            path.write_bytes(original)
        check(0)
        print("PASS verifier accepted valid files and rejected 13 invalid cases")
        if sys.argv[2:] == ["VOLATILE_VERIFIER"]:
            parts = [root / name for name in ("data.img", "metadata.img")]
            manifests = [p.with_suffix(".sha256") for p in parts]
            for i, part in enumerate(parts):
                part.write_bytes(bytes([i]) * 300001)
                manifests[i].write_text(f"{hashlib.sha256(part.read_bytes()).hexdigest()}  {part.name}\n")

            def verify(ok, paths=manifests):
                result = subprocess.run([binary, "--volatile", *paths], cwd=root,
                                        timeout=5, capture_output=True)
                if result.returncode != (0 if ok else 1):
                    raise RuntimeError(result)
            verify(True)
            verify(False, manifests[::-1])
            for part, path in zip(parts, manifests):
                content, row = part.read_bytes(), path.read_bytes()
                for bad in (row[:-1], row + b"x", row.replace(b"  ", b" *")):
                    path.write_bytes(bad)
                    verify(False)
                path.write_bytes(row)
                part.write_bytes(content + b"x")
                verify(False)
                part.unlink()
                part.symlink_to(system)
                verify(False)
                part.unlink()
                part.write_bytes(content)
            verify(True)
            print("PASS volatile pair and 11 rejection cases")


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(strict=True))
