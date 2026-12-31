"""Create a verified init-log variant without copying the read-only sparse disk."""
import os
from pathlib import Path
import re
import runpy
import tempfile

prepared = runpy.run_path(str(Path(__file__).with_name("prepared-h4.py")))
SUFFIX = b" log_buf_len=512K printk.devkmsg=on"


def derive(token, root=prepared["ROOT"]):
    if "J72T_VM_INIT_LOG" in os.environ:
        raise ValueError("Expected a baseline without expanded logging")
    with tempfile.TemporaryDirectory(dir=root, prefix="h4-init-") as folder:
        work = Path(folder)
        prepared["attach"](work, token, root)
        args = (work / "args").read_bytes()
        if (not args.endswith(b" nr_cpus=2 j72t_return=420-dual console=null\n")
                or args.count(b"\n") != 1 or b"log_buf_len=" in args or b"printk.devkmsg=" in args):
            raise ValueError("Expected unmodified dual H4 arguments")
        log = (work / "preparation.log").read_bytes()
        marker = b"VM H4 service timer required\n"
        if log.count(marker) != 1 or b"VM init kernel logging requested" in log:
            raise ValueError("Unexpected H4 preparation log")
        edits = {"args": args[:-1] + SUFFIX + b"\n",
                 "preparation.log": log.replace(marker, b"VM init kernel logging requested\n" + marker)}
        for name, data in edits.items():
            # Detach the temporary link before writing. Never edit an input inode.
            (work / name).unlink()
            with (work / name).open("xb") as out:
                out.write(data)
            (work / name).chmod(0o400)
        os.environ["J72T_VM_INIT_LOG"] = "1"
        try:
            variant = prepared["identity"](work)
        finally:
            del os.environ["J72T_VM_INIT_LOG"]
        target = root / ("h4-boot-" + variant)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        work.rename(target)
        return variant


if __name__ == "__main__":
    mode = os.environ["J72T_VM_PREPARED"]
    if not re.fullmatch("init-[0-9a-f]{64}", mode):
        raise SystemExit("Expected an init-log preparation request")
    print("Prepared H4 digest", derive(mode[5:]))
