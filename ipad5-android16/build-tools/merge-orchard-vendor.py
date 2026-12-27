"""Offline only. Keep the security-enabled J72t vendor and replace its driver set."""
from pathlib import Path
import argparse
import hashlib
import os
import re
import shutil
import subprocess
import tempfile

BASE = "c9700ebe1593d5c888fbe0347a6203b5174db5d8af4a951a53c6ba63f201a439"
DRIVERS = "e2f7e9b6103d11d489d94bb997e3f0954edea4d3cea939b1433c85ad96b2ffa7"
LABEL = b"u:object_r:vendor_file:s0\0"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build(base, drivers, output):
    for file, pin in [(base, BASE), (drivers, DRIVERS)]:
        require(file.is_file() and not file.is_symlink() and digest(file) == pin, "Wrong vendor input")
    base, drivers, output = base.absolute(), drivers.absolute(), output.absolute()
    require(not output.exists() and not output.is_symlink(), "Choose a fresh output")
    with tempfile.TemporaryDirectory(dir=output.parent) as directory:
        work = Path(directory)

        def run(*args):
            return subprocess.run(args, cwd=work, stdout=subprocess.PIPE, check=True,
                                  stderr=subprocess.PIPE, env=dict(os.environ, LC_ALL="C")).stdout

        def extract(image, dest):
            (work / dest).mkdir()
            run("debugfs", "-R", "rdump /lib/modules " + dest, image)
            files = {}
            for f in (work / dest / "modules").iterdir():
                require(re.fullmatch(r"[a-zA-Z0-9_.-]+", f.name) and f.is_file() and not f.is_symlink(),
                        "Unexpected module file")
                files[f.name] = digest(f)
            return files

        old, new = extract(base, "old"), extract(drivers, "new")
        require(len(old) == 44 and set(new) == set(old) | {"videobuf2-dma-sg.ko"}, "Wrong driver sets")
        require(new["modules.load"] == old["modules.load"], "Module startup order changed")
        image = work / "vendor.img"
        shutil.copyfile(base, image)
        image.chmod(0o600)
        run("e2fsck", "-fn", image)
        run("resize2fs", image, "96M")
        (work / "label").write_bytes(LABEL)
        commands = ["rm /lib/modules/" + name for name in sorted(old)]
        for name in sorted(new):
            target = "/lib/modules/" + name
            commands.extend([f"write new/modules/{name} {target}",
                             f"sif {target} mode 0100644", f"sif {target} uid 0", f"sif {target} gid 0",
                             f"ea_set -f label {target} security.selinux"])
        (work / "commands").write_text("\n".join(commands) + "\n")
        run("debugfs", "-w", "-f", "commands", image)
        run("e2fsck", "-fn", image)
        require(extract(image, "readback") == new, "Incomplete module replacement")
        for name in new:
            path = "/lib/modules/" + name
            meta = run("debugfs", "-R", "stat " + path, image)
            require(b"Mode:  0644" in meta and re.search(rb"User:\s+0\s+Group:\s+0\s", meta), name)
            run("debugfs", "-R", f"ea_get -f actual {path} security.selinux", image)
            require((work / "actual").read_bytes() == LABEL, name)
            (work / "actual").unlink()
        for package in ("gatekeeper.nonsecure", "keymint.rust_nonsecure"):
            path = "/apex/com.android.hardware." + package + ".apex"
            before = run("debugfs", "-R", "cat " + path, base)
            require(before.startswith(b"PK") and before == run("debugfs", "-R", "cat " + path, image), path)
        os.link(image, output)
        print("PASS 41 modules, 4 indexes, ownership, modes, SELinux labels, security APEX bytes and ext4")
        print("Host-only vendor SHA256", digest(output))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("base", "drivers", "output"):
        parser.add_argument(key, type=Path)
    a = parser.parse_args()
    build(a.base, a.drivers, a.output)
