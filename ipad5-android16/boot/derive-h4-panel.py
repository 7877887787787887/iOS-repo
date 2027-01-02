"""Derive a VM-only driver variant of a verified expanded-log fixture."""
from hashlib import sha256
from pathlib import Path
import gzip
import os
import runpy
import tempfile
import zlib

prepared = runpy.run_path(str(Path(__file__).with_name("prepared-h4.py")))
PREFETCH = "8d42e61591bf8ed02fd31708f6dff7d30b802f49f3f8be27057bb190af915593"
TIMED_PANEL = "86e86c34e6b9a4f76a0b401fa1ff9d8dca2f3806facba2d85ecdac1a0f83af02"
ORIGINAL = "ad08da87c17c9432e673c81bd472b041ed0f77a23221190abb1a4066ba08d1eb"
PANEL = "7dedc9e40ba491a9304557bda4ac8d4a93f5437a4bfd8aeefd5898b2b7899452"
PANEL633_GUEST = "665eeeace5f9dbd9a2b5a756b003f0e057c30407849a96599a5298e1677fe3df"
RETRY634_GUEST = "85fcbfaec3206a88e31d5130d1d67c786b25f1420b716a3c1a54523fa43473b1"
REJECTIONS = {
    "check": "8a0bd9281ac8d8c79d9005fd8fc73c5cc9451c56408e79157b9a1e7240525bf2",
    "prepare": "db7b79f5a3723580f20f559bf414579101b17d05c303735d3dc0decd6aa17e91",
}


audio = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))


def replace_driver(blob, module, *, sync=False):
    target = b"j72t-vm-pcm.ko" if sync else b"vkms.ko"
    old = audio["TIMING_MODULE"] if sync else ORIGINAL
    panel = TIMED_PANEL if os.environ.get("J72T_VM_PANEL_TIMING") == "1" else PANEL
    if os.environ.get("J72T_VM_PREFETCH") == "1":
        if os.environ.get("J72T_VM_PANEL_TIMING") != "1":
            raise ValueError("Prefetch requires timed panel")
        panel = PREFETCH
    if sha256(module).hexdigest() != (audio["SYNC_MODULE"] if sync else panel):
        raise ValueError("Unrecognized replacement driver")
    return _replace_module(blob, module, target, old)


def rejection_guest(blob, module, stage):
    """Build an isolated negative test from a pinned panel VM boot fixture."""
    if sha256(blob).hexdigest() not in (PANEL633_GUEST, RETRY634_GUEST):
        raise ValueError("Expected a known panel VM initramfs")
    if REJECTIONS.get(stage) != sha256(module).hexdigest():
        raise ValueError("Unexpected VKMS rejection module")
    return _replace_module(blob, module, b"vkms.ko", TIMED_PANEL)


def _replace_module(blob, module, target, old):
    stream = zlib.decompressobj(31)
    stream.decompress(blob)
    if not stream.eof or not stream.unused_data:
        raise ValueError("Missing VM initramfs overlay")
    core = blob[:-len(stream.unused_data)]
    raw = gzip.decompress(stream.unused_data)
    pos, found = 0, []
    while raw[pos:pos+6] == b"070701":
        size = int(raw[pos+54:pos+62], 16)
        namesize = int(raw[pos+94:pos+102], 16)
        name = raw[pos+110:pos+110+namesize]
        start = (pos+110+namesize+3) & ~3
        end = (start+size+3) & ~3
        if name == target + b"\0":
            found.append((pos, start, size, end))
        if name == b"TRAILER!!!\0":
            break
        pos = end
    else:
        raise ValueError("Invalid VM cpio overlay")
    if len(found) != 1:
        raise ValueError("Expected one matching driver")
    pos, start, size, end = found[0]
    if sha256(raw[start:start+size]).hexdigest() != old:
        raise ValueError("Unexpected original driver")
    replaced = (raw[:pos+54] + f"{len(module):08X}".encode() + raw[pos+62:start]
                + module + bytes(-len(module) % 4) + raw[end:])
    return core + gzip.compress(replaced + bytes(-len(replaced) % 512), compresslevel=6, mtime=0)


def derive(token, module, root=prepared["ROOT"], *, sync=False):
    if os.environ.get("J72T_VM_INIT_LOG") != "1":
        raise ValueError("Expected expanded init logging")
    with tempfile.TemporaryDirectory(dir=root, prefix="h4-display-") as folder:
        work = Path(folder)
        prepared["attach"](work, token, root)
        path = work / "guest.gz"
        new = replace_driver(path.read_bytes(), module, sync=sync)
        if sync:
            log = work / "preparation.log"
            data = log.read_bytes()
            before = b"VM silent PCM DMA required " + audio["TIMING_MODULE"].encode()
            after = b"VM silent PCM DMA required " + audio["SYNC_MODULE"].encode()
            if data.splitlines().count(before) != 1:
                raise ValueError("Missing original PCM driver evidence")
            log.unlink()
            with log.open("xb") as out:
                out.write(data.replace(before, after))
            log.chmod(0o400)
        path.unlink()
        with path.open("xb") as out:
            out.write(new)
        path.chmod(0o400)
        variant = prepared["identity"](work)
        target = root / ("h4-boot-" + variant)
        if target.exists() or target.is_symlink():
            raise FileExistsError(target)
        work.rename(target)
        return variant


if __name__ == "__main__":
    mode, token = os.environ["J72T_VM_PREPARED"].split("-", 1)
    if mode not in ("panel", "sync"):
        raise ValueError("Unknown driver variant")
    panel = "vkms-timing.ko" if os.environ.get("J72T_VM_PANEL_TIMING") == "1" else "vkms-panel.ko"
    if os.environ.get("J72T_VM_PREFETCH") == "1":
        panel = "vkms-prefetch.ko"
    module = Path(__file__).with_name("sync-pcm.ko" if mode == "sync" else panel).read_bytes()
    print("Prepared H4 digest", derive(token, module, sync=mode == "sync"))
