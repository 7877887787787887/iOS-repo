"""Combine two verified host trials without changing either trial or a device."""
import argparse
import gzip
from pathlib import Path
import runpy
import tempfile
import zipfile

tools = runpy.run_path(str(Path(__file__).with_name("prepare-return.py")))
checks = tools["checks"]
require, sha = tools["require"], tools["sha"]
SYSTEM = "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae"
VENDOR = "1a98dccd1d599d770ac16c66a74c3b23706b1d072fa5305bf721203e4800a33d"
FIXED_VENDOR = "98d32674324b52833557a7c9eb48f31edde54a80555ca445e74f4362b4d24ab3"


def replace(raw, changes):
    modes, offsets = {}, {}
    before, _ = tools["entries"](raw, modes, offsets)
    for name in sorted(changes, key=lambda k: offsets[k], reverse=True):
        header, start = offsets[name]
        end = (start + len(before[name]) + 3) & ~3
        payload = changes[name]
        raw = (raw[:header + 54] + f"{len(payload):08x}".encode() + raw[header + 62:start]
               + payload + bytes(-len(payload) % 4) + raw[end:])
    raw += bytes(-len(raw) % 512)
    new_modes = {}
    after, _ = tools["entries"](raw, new_modes)
    require(after == {**before, **changes} and modes == new_modes, "Unexpected initrd changes")
    return gzip.compress(raw, mtime=0)


def add_verifier(initrd, helper):
    require(sha(helper) == checks["FAST_VERIFIER"], "Unexpected verifier")
    raw = gzip.decompress(initrd)
    modes = {}
    before, end = tools["entries"](raw, modes)
    name = "bin/verify-images"
    require(name not in before and b"/bin/verify-images /images.sha256" in before["j72t-preinit"],
            "Incompatible preinit")
    raw = raw[:end] + tools["record"](0x70000201, name, 0o100755, helper) + raw[end:]
    raw += bytes(-len(raw) % 512)
    after_modes = {}
    after, _ = tools["entries"](raw, after_modes)
    require(after == {**before, name: helper} and after_modes == {**modes, name: 0o100755},
            "Unexpected verifier archive change")
    return gzip.compress(raw, mtime=0)


def trace_storage(template):
    """Add RAM setup checkpoints to the pinned accelerated trial only."""
    require(sha(template) == checks["FAST_PREINIT"], "Unexpected storage trace input")
    for anchor, stage in (
        (b'"$bb" sh /restore-volatile ', b"restore-templates"),
        (b'"$bb" losetup /dev/loop2 ', b"attach-data"),
        (b'"$bb" losetup /dev/loop3 ', b"attach-metadata"),
        (b'for dev in /dev/loop2 ', b"verify-writable"),
        (b'"$bb" umount -l /volatile', b"detach-volatile"),
    ):
        require(template.count(anchor) == 1, "Unexpected storage hook")
        template = template.replace(anchor, b"progress " + stage + b"\n" + anchor)
    # The Pi samples the diagnostic ACM interface every 200 ms. Give it
    # three opportunities to read the last frame before USB teardown.
    end = b'\n        fi\n    }\n    early_failure()'
    require(template.count(end) == 1, "Unexpected status hook")
    template = template.replace(end, b'''
            case "$stage" in
                first-stage-init|failed-*) "$bb" usleep 600000 || : ;;
            esac''' + end)
    return template


def trace_handoff(template):
    require(sha(template) == checks["STORAGE_PREINIT"], "Unexpected handoff input")
    tail = b'stop_status\n"$bb" umount /proc\n"$bb" umount /sys\n"$bb" umount /dev\nexec /init'
    require(template.rstrip().endswith(tail), "Unexpected init handoff")
    extra = Path(__file__).with_name("trace-handoff.sh").read_bytes().replace(b"\r\n", b"\n")
    return template.rstrip()[:-len(tail)] + extra.rstrip() + b"\n"


def build(source, dev, archive, vendor, output, verifier=None, storage_trace=False, handoff=False):
    storage_trace = storage_trace or handoff
    require(not storage_trace or verifier, "Storage trace requires the verified fast trial")
    require(not output.exists() and not output.is_symlink(), "Choose a new private directory")
    kernel = (dev / "linux").read_bytes()
    board = tools["BOARD"]
    dtb = (dev / board).read_bytes()
    require(sha(dtb) == tools["ORCHARD_DTB"], "Wrong Orchard tree")
    _, files, _ = checks["verify_inputs"](kernel, (dev / "initrd").read_bytes(), tools["DEV_TIMER"],
                                          "e6b9d695f4eb0377ff1a8dd5c0754b31acb50a4d68fdac3aa3308a76141ec15a")
    tools["check_tools"](kernel, files["orchard/return"], True)
    initrd = (source / "initrd").read_bytes()
    _, old, _ = checks["verify_inputs"]((source / "linux").read_bytes(), initrd, tools["TIMER"],
                                        "70b7190834d0a321c135d8a6da9ab1b32df781f32078dfcd1a6fc39ddbe6cc55")
    for name in ("orchard/Image", "orchard/initrd", "orchard/return", "orchard/cmdline",
                 "orchard/SHA256SUMS", "omarchy.uuid.sha256"):
        require(old[name] == files[name], "Recovery or device mismatch")
    require("orchard/armed" not in old, "Unexpected armed state")
    cmd = (dev / "required-args.txt").read_bytes()
    require(cmd == b"rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t "
            b"nr_cpus=1 j72t_return=300 console=tty0 fbcon=nodefer loglevel=7 j72t.usbtrace=1\n",
            "Command line changed")
    vendor_pin = sha(vendor.read_bytes())
    require(vendor_pin in (VENDOR, FIXED_VENDOR), "Unrecognized combined vendor")
    manifest = f"{SYSTEM}  system.img\n{vendor_pin}  vendor.img\n".encode()
    hashes = checks["manifest"](manifest)
    new_name = checks["stage_name"](hashes).encode()
    old_name = checks["image_root"](old["j72t-preinit"], checks["manifest"](old["images.sha256"]))
    require(old_name.name.encode() != new_name, "Staged directories collide")
    changes = {k: files[k] for k in ("storage/nvme-core.ko", "storage/nvme.ko")}
    changes["images.sha256"] = manifest
    template = Path(__file__).with_name("j72t-preinit").read_bytes().replace(b"\r\n", b"\n")
    require(sha(template) == checks["TRACE_PREINIT"], "Wrong panel preinit")
    if verifier:
        template = template.replace(b'"$bb" sha256sum -c /images.sha256',
                                    b'/bin/verify-images /images.sha256')
        require(sha(template) == checks["FAST_PREINIT"], "Wrong accelerated preinit")
        if storage_trace:
            template = trace_storage(template)
            require(sha(template) == checks["STORAGE_PREINIT"], "Wrong storage trace")
            if handoff:
                template = trace_handoff(template)
                require(sha(template) == checks["HANDOFF_PREINIT"], "Wrong handoff trace")
    changes["j72t-preinit"] = template.replace(b"j72t-android", new_name)
    require(checks["image_root"](changes["j72t-preinit"], hashes).name.encode() == new_name, "Wrong stage")
    rebuilt = replace(gzip.decompress(initrd), changes)
    if verifier:
        rebuilt = add_verifier(rebuilt, verifier.read_bytes())
    checks["verify_inputs"](kernel, rebuilt, tools["DEV_TIMER"], sha(rebuilt))
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        trial = Path(tmp) / "trial"
        trial.mkdir(mode=0o700)
        artifacts = {"linux": kernel, "initrd": rebuilt, board: dtb, "images.sha256": manifest,
                     "required-args.txt": cmd, "HOST-ONLY.txt": b"Offline only. No proven hardware return.\n"}
        for name, payload in artifacts.items():
            (trial / name).write_bytes(payload)
        (trial / "SHA256SUMS").write_text("".join(f"{sha(v)}  {k}\n" for k, v in artifacts.items()))
        with zipfile.ZipFile(archive) as z, z.open("pair/system.img") as f:
            checks["verify_image"](f, SYSTEM, "system.img")
        with vendor.open("rb") as f:
            checks["verify_image"](f, vendor_pin, "vendor.img")
        trial.rename(output)
    print("Private ramdisk SHA256", sha(rebuilt))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "development", "archive", "vendor", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--verifier", type=Path, help="Pinned static ARM64 SHA-256 verifier")
    parser.add_argument("--storage-trace", action="store_true", help="Trace temporary storage over USB")
    parser.add_argument("--handoff", action="store_true", help="Trace storage and final cleanup")
    args = parser.parse_args()
    build(args.source, args.development, args.archive, args.vendor, args.output, args.verifier,
          args.storage_trace, args.handoff)
