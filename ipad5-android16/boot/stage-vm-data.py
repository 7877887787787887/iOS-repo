"""Grow the blank, per-boot VM /data filesystem. Never opens any host device."""
from pathlib import Path
import hashlib
import os
import re
import subprocess
from tempfile import TemporaryDirectory

CHUNK = 16384
NEW_MIB = 768


def overlap_checks(script):
    """VM only. Require both read-only image verification and fresh data before attachment."""
    mount = b'"$bb" mount -t tmpfs -o size=832m,nosuid,nodev,noexec tmpfs /volatile\n'
    restore = b'"$bb" sh /restore-volatile "$bb" /templates /volatile\n'
    verify = b'/bin/verify-images /images.sha256\n'
    traced = b"progress temporary-storage\n" + mount + b"progress restore-templates\n"
    if traced + restore in script:
        mount = traced
    if (script.count(verify) != 1 or script.count(mount + restore) != 1
            or script.index(verify) > script.index(mount)):
        raise ValueError("Unknown VM verification order")
    guard = (mount + restore.rstrip(b"\n") + b' &\nrestore_pid=$!\n'
             b'images_ok=0\n/bin/verify-images /images.sha256 && images_ok=1\n'
             b'wait "$restore_pid" || exit 1\n[ "$images_ok" = 1 ] || exit 1\n')
    return script.replace(mount + restore, b"").replace(verify, guard)


def stage(files, checks, helper, script):
    root = Path.cwd()
    require = checks["require"]
    require(root.parent == Path("/dev/shm") and re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", root.name)
            and root.stat().st_uid == os.getuid() and not root.stat().st_mode & 0o077,
            "Expected disposable VM in tmpfs")
    require(helper.is_file() and helper.stat().st_size < 8 << 20, "Expected ARM64 verifier")
    tool = helper.read_bytes()
    require(hashlib.sha256(tool).hexdigest() == checks["VOLATILE_VERIFIER"], "Wrong volatile verifier")
    restore = files["restore-volatile"]
    if hashlib.sha256(restore).hexdigest() != checks["FAST_RESTORE"]:
        require(hashlib.sha256(restore).hexdigest() == checks["ORIGINAL_RESTORE"], "Unknown restore script")
        restore = restore.replace(b'    "$bb" sha256sum -c "$templates/$name.sha256"\n', b'')
        restore += b'/bin/verify-images --volatile "$templates/data.sha256" "$templates/metadata.sha256"\n'
        require(hashlib.sha256(restore).hexdigest() == checks["FAST_RESTORE"], "Wrong fast restore")
    require(script.count(b"size=432m,") == 1, "Unknown tmpfs limit")
    checks["check_template"](files, "data", 384)
    changes = {}
    with TemporaryDirectory(dir=root) as tmp:
        image = Path(tmp) / "data.img"
        with image.open("xb") as out:
            out.truncate(384 << 20)
            for name, data in files.items():
                if name.startswith("templates/data/"):
                    out.seek(int(name.split("/")[-1]) * CHUNK)
                    out.write(data)
        subprocess.run(["resize2fs", image, f"{NEW_MIB}M"], check=True, capture_output=True)
        # The archived 384 MiB template has user and group quotas only.
        # Add the project quota inode vold needs to label app directories.
        subprocess.run(["tune2fs", "-O", "project", "-Q", "prjquota", image],
                       check=True, capture_output=True)
        subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        require(image.stat().st_size == NEW_MIB << 20, "Unexpected expanded data size")
        fields = subprocess.check_output(["dumpe2fs", "-h", image], stderr=subprocess.PIPE,
                                         text=True, env=dict(os.environ, LC_ALL="C"))
        info = dict(row.split(":", 1) for row in fields.splitlines() if ":" in row)
        require({"quota", "project", "encrypt", "verity"} <= set(info["Filesystem features"].split())
                and all(int(info[k + " quota inode"]) > 0 for k in ("User", "Group", "Project")),
                "Lost Android filesystem features")
        digest = hashlib.sha256()
        with image.open("rb") as src:
            blank = bytes(CHUNK)
            for i in range(image.stat().st_size // CHUNK):
                block = src.read(CHUNK)
                digest.update(block)
                name = f"templates/data/{i}"
                # Override old blocks even when resizing cleared them.
                if block != files.get(name, blank):
                    changes[name] = block
        changes["templates/data.size"] = f"{image.stat().st_size}\n".encode()
        changes["templates/data.sha256"] = f"{digest.hexdigest()}  data.img\n".encode()
    checks["check_template"]({**files, **changes}, "data", NEW_MIB)
    changes.update({"bin/verify-images": tool, "restore-volatile": restore})
    for name, data in changes.items():
        dest = root / "extra" / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as output:
            output.write(data)
        dest.chmod(0o755 if name in ("bin/verify-images", "restore-volatile") else 0o600)
    print("VM only: checked sparse 768 MiB data and fast restore verifier")
    return script.replace(b"size=432m,", b"size=832m,")
