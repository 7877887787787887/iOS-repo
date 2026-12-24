"""Apply the tested two-route guard to the pinned iPad audio sources."""
import hashlib
from pathlib import Path
import shutil
import sys
import tempfile


BASE = "3d2a445264f420c221ac76a7625108460b0f38b5f141cffc68b8f51a0c7ec783"
TESTED = "820e4a963aca0456d255228073c4aa52f0e03afcc528a55014763c8c93cc74a5"


def prepare(device, interfaces):
    source = device / "android-stage/audio-primary/alsa_controls.c"
    staged = interfaces / "audio/aidl/default/primary/alsa_controls.c"
    changes = {}
    for path in (source, staged):
        if path.is_symlink():
            raise ValueError(f"Refusing symlink {path}")
        if path == staged and not path.exists():
            continue  # The shared staging script copies the prepared file.
        raw = path.read_bytes()
        data = raw.replace(b"\r\n", b"\n")
        digest = hashlib.sha256(data).hexdigest()
        if digest == TESTED:
            continue
        if digest != BASE:
            raise ValueError(f"Unexpected ALSA source, leaving files unchanged: {path}")
        data = data.replace(b"unsigned selected;",
                            b"unsigned selected = 2;  // Neither of the two valid routes.")
        marker = b"    if (result == 0) result = control_info(fd, playback_name"
        data = data.replace(marker, b"    if (result == 0 && selected >= 2) result = -EINVAL;\n" + marker)
        if hashlib.sha256(data).hexdigest() != TESTED:
            raise ValueError("Generated audio source differs from the tested version")
        changes[path] = data.replace(b"\n", b"\r\n") if b"\r\n" in raw else data
    if staged.exists() and changes.get(source, source.read_bytes()) != changes.get(staged, staged.read_bytes()):
        raise ValueError("ALSA staging copies would differ")
    for path, data in changes.items():
        with tempfile.TemporaryDirectory(dir=path.parent) as folder:
            tmp = Path(folder) / path.name
            tmp.write_bytes(data)
            shutil.copymode(path, tmp)
            tmp.replace(path)
    print(f"Verified J72t audio route guard, updated {len(changes)} files")


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
