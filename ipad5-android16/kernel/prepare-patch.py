"""Derive a J72t patch from the verified source archive and pinned Android 7.3 files."""
from difflib import unified_diff
import os
from pathlib import Path
import re
import subprocess

base = Path(os.environ["J72T_WORK"])
src = base / "kernel-source"
ack = base / "ack-reference"
out = Path(__file__).resolve().parent / "j72t-android-storage.patch"
# Balance the older patch's four leading and three trailing context lines.
display = (ack / "adbe-argb-primary.patch").read_text()
changes = [display.replace("@@ -860,7 +860,9 @@", "@@ -861,6 +861,8 @@")
           .replace("adbe_plane_funcs = {\n };\n", "adbe_plane_funcs = {\n")]
for name in ["drivers/md/Kconfig","drivers/md/Makefile","include/linux/blk_types.h","include/linux/blk-crypto.h","block/bio.c","block/blk-crypto-fallback.c","fs/crypto/block.c","include/linux/fscrypt.h","fs/f2fs/data.c","drivers/md/dm-default-key.c"]:
    original = src / name
    before = original.read_text().splitlines(True) if original.exists() else []
    after = (ack / name).read_text().splitlines(True)
    diff = "".join(unified_diff(before, after, "a/" + name if before else "/dev/null", "b/" + name))
    header, *hunks = re.split(r"(?m)(?=^@@ -)", diff)
    relevant = [h for h in hunks if re.search(r"default[-_]key", h, re.I)]
    if name == "drivers/md/dm-default-key.c":
        if before:
            raise ValueError("Expected an unmodified Orchard kernel")
        relevant = hunks
    if not relevant or (name not in {"block/bio.c", "drivers/md/Makefile", "drivers/md/Kconfig"}
                        and relevant != hunks):
        raise ValueError("Review the source diff for " + name)
    changes.append(header + "".join(relevant))
patch = "".join(changes)
subprocess.run(["patch", "--dry-run", "--batch", "--fuzz=0", "-p1"], cwd=src,
               input=patch, text=True, check=True)
out.write_text(patch)
