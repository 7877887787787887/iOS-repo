#!/usr/bin/env python3
"""Capture a running J72t Orchard entry or assemble a separate offline return trial."""
import argparse
import gzip
import hashlib
import io
import os
from pathlib import Path
import re
import runpy
import struct
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve().parent
checks = runpy.run_path(str(HERE / "check-ram-boot.py"))
require = checks["require"]
entries = checks["binder"]["entries"]
TIMER = "f0faffe10baa1865639b337f002f8358292b27e6615227db8dc306f9c0ac2923"
HELPER = "053fe24869189888f1128f33fa15f981339c0f2fd890c3016c4148f425dfa3a2"
RELEASE = b"7.3.0-rc1-orchard-apple-16k"
BOARD = "s8003-j72t.dtb"
# Orchard's published apple-16k files. The Android DTB has a different digest.
ORCHARD_IMAGE = "1f52f555e49587d7f09e2446af1af7af2968a24caa3c0123ca14fdddcda93577"
ORCHARD_DTB = "e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358"
FILES = ("Image", "initrd", "cmdline", "binding", "entry", BOARD)


def sha(data):
    return hashlib.sha256(data).hexdigest()


DEV_TIMER = "e04ab87d32fdd6acb734d4a824899c460cddaa9085973ca579de16034b7dd9f8"


BUILTIN_TIMER = "1a477ef0b5f78e28999cb141d066700c85c9ba33c550248be94bb3c57d873650"
BUILTIN_INITRD = "12beb16a3f08242c2ce64a05bb22f85dd145da4784ccb7f321245095dc250a8c"


H4_TIMER = "91d64777e76181e80999b0377a490e84079c05fb9ce73854479f2de3fe844971"
SERVICE_TIMER = "35847d97b19a2fee814bc235866ef98973171db753a11687e7743c6b55b99de2"
ADBE_INITRD = "02173e7d92348100ad81f11d0e43a26e018467a6d89055623c945d2170bc6396"
SERVICE_INITRD = "82a606a8980867d680c2a100e3872adadf6142a0b790dfe4f8dc3c8e95fd95dd"


def check_tools(linux, helper, development=False, *, builtin=False, service=False, h4=False):
    require(not h4 or service, "H4 requires service recovery")
    require(not service or (development and not builtin), "Expected separate service kernel")
    require(not builtin or development, "Built-in firmware is a development profile")
    expected = BUILTIN_TIMER if builtin else DEV_TIMER if development else TIMER
    if service:
        expected = H4_TIMER if h4 else SERVICE_TIMER
    require(sha(linux) == expected and sha(helper) == HELPER,
            "Unexpected timer kernel or return helper")
    image = gzip.decompress(linux)
    require(b"j72t_return=" in image and b"J72t timed trial enabled" in image, "Missing timer")
    if service:
        require(b"J72t timed trial enabled for 420 seconds" in image and b"j72t_renew" in image
                and b"android_usb" in image, "Missing service timer or USB state")
    require(helper[:6] == b"\x7fELF\x02\x01" and struct.unpack_from("<HH", helper, 16) == (2, 183),
            "Expected ARM64 static executable")
    start, = struct.unpack_from("<Q", helper, 32)
    step, count = struct.unpack_from("<HH", helper, 54)
    loads = 0
    for index in range(count):
        kind, _, offset, address, _, _, _, align = struct.unpack_from("<IIQQQQQQ", helper, start + index * step)
        require(kind != 3, "Return helper requires a dynamic loader")
        if kind == 1:
            require(align >= 16384 and (address - offset) % 16384 == 0, "Incompatible ELF alignment")
            loads += 1
    require(loads > 0, "Missing return helper segments")


def check_original(original):
    image = original["Image"]
    require(len(image) >= 64 and image[56:60] == b"ARMd", "Not an uncompressed ARM64 Image")
    _, size, flags = struct.unpack_from("<QQQ", image, 8)
    require(flags & 7 == 4 and size >= len(image) and b"Linux version " + RELEASE + b" " in image,
            "Wrong Orchard kernel release or page size")
    initrd = original["initrd"]
    require(initrd.startswith((b"070701", b"070702", b"\x1f\x8b", b"\xfd7zXZ\0",
                               b"\x28\xb5\x2f\xfd", b"\x04\x22\x4d\x18", b"\x02\x21\x4c\x18")),
            "Missing or unrecognized Orchard initrd")
    require(re.fullmatch(rb"[a-f0-9]{64}\n?", original["binding"]), "Invalid partition binding")
    cmd = original["cmdline"]
    require(len(cmd) < 2048 and re.fullmatch(rb"[ -~]+\n", cmd), "Invalid original command line")
    words = cmd.split()
    roots = [word for word in words if word.startswith(b"root=")]
    require(len(roots) == 1 and re.fullmatch(rb"root=PARTUUID=[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}",
                                           roots[0], re.IGNORECASE)
            and b"rootwait" in words and b"rw" in words, "Expected one Orchard root and rootwait")
    require(not any(w.startswith((b"rdinit=", b"init=", b"j72t_return=", b"androidboot.")) for w in words)
            and b"ro" not in words and b"--" not in words and b" rootwait" in cmd,
            "Unexpected init override or trial arguments")
    return roots[0].split(b"=", 2)[2].decode("ascii")


def check_entry(original):
    partuuid = check_original(original)
    require(sha(original["Image"]) == ORCHARD_IMAGE and sha(original[BOARD]) == ORCHARD_DTB,
            "Unexpected published Orchard kernel or board tree")
    fields = {}
    initrds = []
    for line in original["entry"].decode("ascii").splitlines():
        key, sep, value = line.partition(" ")
        require(sep and value and key not in fields, "Malformed or duplicate boot field")
        if key == "initrd":
            initrds.append(value)
        else:
            fields[key] = value
    require(set(fields) == {"title", "version", "sort-key", "linux", "devicetree", "options", "architecture"}
            and fields["version"] == RELEASE.decode() and fields["architecture"] == "aa64"
            and fields["sort-key"] in ("omarchy", "omarchy-a"), "Unexpected Orchard entry format or version")
    token = fields["sort-key"] + "-" + partuuid.split("-")[0]
    prefix = f"/{token}/{RELEASE.decode()}/"
    require(fields["linux"] == prefix + "linux" and fields["devicetree"] == prefix + BOARD
            and initrds and initrds[0] == prefix + "initrd", "Wrong boot entry paths")
    require(fields["options"].encode().split() == original["cmdline"].split(), "Boot options mismatch")
    extras = []
    for path in initrds[1:]:
        name = path.removeprefix(prefix + "initrd.d/")
        require(path != name and re.fullmatch(r"[A-Za-z0-9_-][A-Za-z0-9_.-]*", name),
                "Unsafe extra initrd path")
        extras.append(name)
    require(extras == sorted(set(extras)), "Duplicate or unordered initrd parts")
    return token, extras


def regular(root, *parts):
    path = root
    for part in parts:
        path = path / part
        require(not path.is_symlink(), "Symlink in Orchard path")
    require(path.is_file(), "Missing Orchard file")
    return path.read_bytes()


def installed_files(root, token, cmdline, binding):
    version = RELEASE.decode()
    require(re.fullmatch(r"omarchy(?:-a)?-[a-fA-F0-9]{8}", token), "Unexpected Orchard token")
    entry = regular(root, "boot", "loader", "entries", f"{token}-{version}.conf")

    def matched(name, *source):
        data = regular(root, "usr", "lib", "modules", version, *source)
        require(data == regular(root, "boot", token, version, name), "Boot copy mismatch for " + name)
        return data

    kernel = matched("linux", "vmlinuz")
    original = {"Image": gzip.decompress(kernel) if kernel.startswith(b"\x1f\x8b") else kernel,
                "initrd": matched("initrd", "initrd"), BOARD: matched(BOARD, "dtb", BOARD),
                "entry": entry, "cmdline": cmdline, "binding": binding}
    expected, extras = check_entry(original)
    require(expected == token, "Boot token mismatch")
    parts = bytearray(original["initrd"])
    for name in extras:
        data = regular(root, "etc", "orchard", "initrd.d", name)
        # boot-entries writes the four-byte alignment padding into the boot copy.
        saved = regular(root, "boot", token, version, "initrd.d", name)
        require(data and saved == bytes(-len(parts) % 4) + data, "Extra initrd mismatch")
        parts.extend(saved)
    original["initrd"] = bytes(parts)
    return original


def check_mount(mountinfo, device):
    mounted = []
    for line in mountinfo.splitlines():
        left, _, right = line.partition(" - ")
        number, root, target = left.split()[2:5]
        require(not target.startswith("/boot/"), "Unexpected nested boot mount")
        if target == "/boot" and not right.startswith("autofs "):
            mounted.append((number, root, right.split()[0]))
    require(mounted == [(device, "/", "vfat")], "Orchard boot partition is not mounted uniquely at /boot")


def read_installation():
    require(Path("/proc/device-tree/compatible").read_bytes().split(b"\0")[:2]
            == [b"apple,j72t", b"apple,s8003"], "Wrong board")
    require(os.uname().release.encode() == RELEASE and os.sysconf("SC_PAGE_SIZE") == 16384,
            "Unexpected running Orchard kernel")
    major, minor = checks["check_layout"](Path("/sys/class/block"))
    device = os.makedev(major, minor)
    disk_name = checks["orchard_namespace"](Path("/sys/class/block"))
    root_part = Path("/dev") / (disk_name + "p3")
    require(Path("/").stat().st_dev == device and root_part.stat().st_rdev == device,
            "Root is not the expected Omarchy partition")
    with root_part.open("rb", buffering=0) as disk:
        disk.seek(1024)
        sb = disk.read(1024)
    binding = sha(sb[104:120]).encode()
    checks["check_binding"](sb, binding)
    config = regular(Path("/"), "etc", "orchard", "boot-entry").decode("ascii")
    tokens = re.findall(r"^token=(.+)$", config, re.M)
    boot_ids = re.findall(r"^boot_partuuid=([A-Fa-f0-9-]+)$", config, re.M)
    require(len(tokens) == len(boot_ids) == 1, "Missing or ambiguous boot configuration")
    boot = Path("/dev/disk/by-partuuid") / boot_ids[0].lower()
    require(boot.resolve(strict=True) == Path("/dev") / (disk_name + "p2"), "Unexpected boot partition")
    boot_dev = Path("/sys/class/block") / (disk_name + "p2") / "dev"
    check_mount(Path("/proc/self/mountinfo").read_text(), boot_dev.read_text().strip())
    require(Path("/boot").stat().st_dev == boot.stat().st_rdev, "Boot mount changed")
    original = installed_files(Path("/"), tokens[0], Path("/proc/cmdline").read_bytes(), binding)
    require(Path("/proc/version").read_bytes().strip() in original["Image"], "Kernel does not match running build")
    partuuid = check_original(original)
    require((Path("/dev/disk/by-partuuid") / partuuid.lower()).stat().st_rdev == device,
            "Command line points to another partition")
    return original


def checked_installation():
    # Never rely on a prior inspect invocation. A different kernel may now
    # be staged, or Orchard may have restarted with a different memory map.
    installed = read_installation()
    original = checks["boot_properties"]("/sys/firmware/fdt")
    banks = checks["memory_banks"](Path("/proc/device-tree"), original)
    checks["check_handoff"]()
    return installed, len(banks)


def inspect_orchard():
    _, count = checked_installation()
    print("PASS installed Orchard entry, kernel, initrd, board tree and Omarchy root")
    print(f"PASS boot and running memory maps agree, {count} RAM banks and separate 18 MiB NVMe reservation")
    print("PASS kernel file loading configured, no other kernel staged, utility found")
    print("Read-only inspection only. Android files, placement, write protection and actual return remain unverified.")


def capture():
    # Only read the installed Linux system. The private archive goes to the SSH caller.
    require(not sys.stdout.isatty(), "Redirect the private archive to a new local file")
    original, _ = checked_installation()
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_STORED) as archive:
        for name in FILES:
            archive.writestr(name, original[name])
    data = buffer.getvalue()
    print("Private capture SHA-256", sha(data), file=sys.stderr)
    sys.stdout.buffer.write(data)


def unpack_capture(data, pin):
    require(sha(data) == pin, "Capture digest mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        require(archive.namelist() == list(FILES), "Unexpected capture contents")
        original = {name: archive.read(name) for name in FILES}
    check_entry(original)
    return original


def record(inode, path, mode, payload):
    name = path.encode("ascii") + b"\0"
    fields = (inode, mode, 0, 0, 2 if mode == 0o40700 else 1, 0, len(payload), 0, 0, 0, 0, len(name), 0)
    head = b"070701" + "".join(f"{v:08x}" for v in fields).encode() + name
    return head + bytes(-len(head) % 4) + payload + bytes(-len(payload) % 4)


def pack(raw, original, helper):
    before, trailer = entries(raw)
    require(not any(n == "orchard" or n.startswith("orchard/") for n in before), "Already has recovery files")
    require(before["omarchy.uuid.sha256"].strip() == original["binding"].strip(), "Different Omarchy partition")
    check_entry(original)
    contents = {"return": helper, **{key: original[key] for key in ("Image", "initrd", "cmdline")}}
    contents["SHA256SUMS"] = "".join(f"{sha(data)}  {name}\n" for name, data in contents.items()).encode()
    extra = [record(0x70000100, "orchard", 0o40700, b"")]
    for i, (name, data) in enumerate(contents.items(), 1):
        extra.append(record(0x70000100 + i, "orchard/" + name, 0o100700 if name == "return" else 0o100400, data))
    rebuilt = raw[:trailer] + b"".join(extra) + raw[trailer:]
    rebuilt += bytes(-len(rebuilt) % 512)
    modes = {}
    after, _ = entries(rebuilt, modes)
    expected = {**before, "orchard": b"", **{"orchard/" + name: data for name, data in contents.items()}}
    require(after == expected and modes["orchard/return"] == 0o100700, "Ramdisk readback failed")
    return gzip.compress(rebuilt, mtime=0)


DEV_PREINIT = "c30eb44755d241abc6ffad73f5bd5a94713b09874661279c8eff461d432d65f6"


def staged_pair(raw, trace=False, development=False):
    # Change only the four fixed directory references in the pinned script.
    offsets, modes = {}, {}
    files, _ = entries(raw, modes, offsets)
    old = files["j72t-preinit"]
    require(sha(old) == (DEV_PREINIT if development else checks["BASE_PREINIT"]), "Unexpected source preinit")
    template = old
    if trace:
        template = (HERE / "j72t-preinit").read_bytes().replace(b"\r\n", b"\n")
        require(sha(template) == checks["TRACE_PREINIT"], "Unexpected trace preinit")
    hashes = checks["manifest"](files["images.sha256"])
    name = checks["stage_name"](hashes)
    script = template.replace(b"j72t-android", name.encode())
    require(checks["image_root"](script, hashes) == Path("/") / name, "Wrong image directory")
    header, start = offsets["j72t-preinit"]
    # newc c_filesize is the seventh 8-digit field after the magic.
    end = (start + len(old) + 3) & ~3
    result = (raw[:header + 54] + f"{len(script):08x}".encode() + raw[header + 62:start]
              + script + bytes(-len(script) % 4) + raw[end:])
    result += bytes(-len(result) % 512)
    after_modes = {}
    after, _ = entries(result, after_modes)
    require(after_modes == modes and after == {**files, "j72t-preinit": script},
            "Staging changed unrelated files")
    return result


def assemble(args):
    linux = args.timer.read_bytes()
    helper = args.helper.read_bytes()
    check_tools(linux, helper, args.development)
    kernel_pin = checks["DEV_KERNEL" if args.development else "LINUX"]
    initrd_pin = checks["DEV_INITRD" if args.development else "INITRD"]
    original = unpack_capture(args.capture.read_bytes(), args.capture_sha256)
    require(not args.output.exists() and not args.output.is_symlink(), "Choose a new private directory")
    checks["check_archive"](args.archive, kernel_pin, initrd_pin)
    with zipfile.ZipFile(args.archive) as archive:
        raw = checks["verified_bytes"](archive.read("bound/initrd"), initrd_pin, "initrd")
    trace = getattr(args, "trace_stage", False)
    require(not trace or args.staged_pair, "Tracing requires staged pair")
    if args.staged_pair:
        require(not args.development or trace, "Staged development requires trace preinit")
        raw = staged_pair(raw, trace, args.development)
    initrd = pack(raw, original, helper)
    _, files, _ = checks["verify_inputs"](linux, initrd, DEV_TIMER if args.development else TIMER, sha(initrd))
    # This describes an experiment, never a default boot entry.
    cmd = b"rdinit=/j72t-preinit androidboot.hardware=j72t androidboot.fstab_suffix=j72t nr_cpus=1 j72t_return=300\n"
    if trace:
        cmd = cmd.rstrip() + b" console=tty0 fbcon=nodefer loglevel=7 j72t.usbtrace=1\n"
    artifacts = {"linux": linux, "initrd": initrd, "images.sha256": files["images.sha256"],
                 "required-args.txt": cmd,
                 "HOST-ONLY.txt": b"Private offline experiment. No recovery handoff verified. Do not install.\n"}
    if trace and args.development:
        # Store the matching template for offline Orchard layout tests only.
        with zipfile.ZipFile(args.archive) as archive:
            tree = archive.read("bound/" + BOARD)
        require(sha(tree) == ORCHARD_DTB and tree == original[BOARD], "Orchard DTB mismatch")
        artifacts[BOARD] = tree
    with tempfile.TemporaryDirectory(dir=args.output.parent) as temp:
        stage = Path(temp) / "trial"
        stage.mkdir(mode=0o700)
        for name, data in artifacts.items():
            (stage / name).write_bytes(data)
        sums = "".join(f"{sha(data)}  {name}\n" for name, data in artifacts.items())
        (stage / "SHA256SUMS").write_bytes(sums.encode())
        checks["binder"]["checked"](stage, artifacts.keys())
        stage.rename(args.output)
    print("Private host-only trial prepared. No bootloader changes. Return unverified.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("inspect", help="Check the installed Orchard system without copying files or loading a kernel")
    sub.add_parser("capture", help="Read installed Orchard files on the running J72t and emit a private ZIP")
    build = sub.add_parser("assemble", help="Prepare a new private host directory from verified inputs")
    for name in ("archive", "timer", "helper", "capture", "output"):
        build.add_argument("--" + name, type=Path, required=True)
    build.add_argument("--capture-sha256", required=True)
    build.add_argument("--staged-pair", action="store_true", help="Use the separate system-digest directory")
    build.add_argument("--trace-stage", action="store_true", help="Use the pinned diagnostic guard and framebuffer console")
    build.add_argument("--development", action="store_true", help="Require the e136b3f Android kernel and matching timer")
    args = parser.parse_args()
    if args.command == "inspect":
        inspect_orchard()
    elif args.command == "capture":
        capture()
    else:
        assemble(args)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, EOFError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        raise SystemExit(f"BLOCK {exc}") from exc
