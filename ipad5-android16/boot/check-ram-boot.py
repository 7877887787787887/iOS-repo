#!/usr/bin/env python3
"""Check a J72t archive or live prerequisites without loading a kernel or mounting images."""
import argparse
import ctypes
import gzip
import hashlib
import os
import re
import runpy
import shutil
import stat
import struct
import subprocess
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
binder = runpy.run_path(str(HERE / "bind-export.py"))
require = binder["require"]
# Known private startup export. Other profiles need their own independently recorded pins.
INITRD = "4f1aede4a689167d633cd312ce1ee4fb2ee5059e92d3911f68e642487b794775"
LINUX = "3aa14d6bc30f8627a5fc8f890da43190d78f88f41919adb7eaaff0abef01fd96"
STATIC_DTB = "432bb97972e1b954c9c48b58d402fa71aa7db01d7a8ed026e6463162b69d4a9f"
PARTS = ("system.img", "vendor.img")
DEV_KERNEL = "38633b2a9e311d441ca856f54622e7081e6b03c746d5dce747e3c8cbd7af99c1"
DEV_INITRD = "8ab1dfbf704e6d3489b6535e8e335e5bb2a6b74ac6ffd402c961b66520409533"
DEV_DTB = "e7a0a0c4d77849ea73e15e35b755aec563d57eaa8ba56d6138c898f351189358"
HMB = "reserved-memory/nvme-hmb@0"
PCIE = "soc/pcie@610000000"


def memory_properties(banks, fields, read):
    # The J72t PCIe controller consumes the HMB by phandle. A valid but
    # disconnected reserved-memory node cannot establish the storage layout.
    props = {"compatible": read("", "compatible")}
    required = {
        "": ("#address-cells", "#size-cells"),
        "reserved-memory": ("#address-cells", "#size-cells", "ranges"),
        HMB: ("reg", "no-map", "phandle"),
        PCIE: ("compatible", "apple,nvme-hmb"),
        **{bank: ("reg", "device_type") for bank in banks},
    }
    for node, names in required.items():
        present = set(fields(node))
        for name in names:
            require(name in present, f"Missing {node}/{name}")
            props[f"{node}/{name}".lstrip("/")] = read(node, name)
        if "status" in present:
            require(read(node, "status") in (b"ok\0", b"okay\0"), f"Inactive node /{node}")
        require(node != HMB or "reusable" not in present, "Reusable NVMe reservation")
    return props


def verified_bytes(data, expected, name):
    require(hashlib.sha256(data).hexdigest() == expected, f"Unexpected {name} digest")
    return gzip.decompress(data)


def manifest(data):
    hashes = {}
    for line in data.splitlines(keepends=True):
        match = re.fullmatch(rb"([a-f0-9]{64})  (system|vendor)\.img\n", line)
        require(match is not None, "Invalid image binding")
        name = match[2].decode("ascii") + ".img"
        require(name not in hashes, "Duplicate image binding")
        hashes[name] = match[1].decode("ascii")
    require(set(hashes) == set(PARTS), "Missing image binding")
    return hashes


def check_ext4(header, size, name):
    # The J72t profile uses raw 4 KiB ext4. s_state must be clean, independently
    # of the needs-recovery bit in s_feature_incompat.
    require(len(header) >= 2048 and header[1080:1084] == b"\x53\xef\x01\x00",
            f"{name}: missing or unclean ext4 superblock")
    incompat, = struct.unpack_from("<I", header, 1120)
    require(not incompat & 4, f"{name}: journal recovery required")
    log_size, = struct.unpack_from("<I", header, 1048)
    blocks, = struct.unpack_from("<I", header, 1028)
    if incompat & 0x80:
        blocks |= struct.unpack_from("<I", header, 1360)[0] << 32
    require(log_size == 2 and blocks * 4096 == size, f"{name}: wrong filesystem size or block size")


def verify_image(stream, expected, name):
    header = stream.read(2048)
    digest = hashlib.sha256(header)
    length = len(header)
    while chunk := stream.read(1024 * 1024):
        digest.update(chunk)
        length += len(chunk)
    check_ext4(header, length, name)
    require(digest.hexdigest() == expected, f"{name}: digest differs from ramdisk")
    print("PASS", name, length, "bytes, clean header and matching bound digest")


def check_template(files, part, mib):
    base = "templates/" + part
    length = mib << 20
    require(files.get(base + ".size") == f"{length}\n".encode(), f"Unexpected {part} template size")
    size = 16384
    zero = bytes(size)
    blocks = {}
    for name, data in files.items():
        if name.startswith(base + "/"):
            index = name[len(base) + 1:]
            require(index.isdecimal() and str(int(index)) == index and int(index) < length // size
                    and len(data) == size, f"Invalid {part} template chunk")
            blocks[int(index)] = data
    check_ext4(blocks.get(0, b""), length, part)
    digest = hashlib.sha256()
    for index in range(length // size):
        digest.update(blocks.get(index, zero))
    wanted = f"{digest.hexdigest()}  {part}.img\n".encode()
    require(files.get(base + ".sha256") == wanted, f"{part} template digest mismatch")


def verify_inputs(kernel, initrd, kernel_sha, initrd_sha):
    image = verified_bytes(kernel, kernel_sha, "kernel")
    require(len(image) >= 64 and image[56:60] == b"ARMd", "Not an ARM64 kernel")
    offset, size, flags = struct.unpack_from("<QQQ", image, 8)
    require(flags & 7 == 4 and size >= len(image), "Expected little-endian 16 KiB ARM64 image")
    modes = {}
    files, _ = binder["entries"](verified_bytes(initrd, initrd_sha, "initrd"), modes)
    require(modes.get("images.sha256") == 0o100400, "Missing read-only binding")
    hashes = manifest(files["images.sha256"])
    require(re.fullmatch(rb"[a-f0-9]{64}\n?", files.get("omarchy.uuid.sha256", b"")),
            "Missing private Omarchy partition binding")
    for name in ("init", "j72t-preinit", "restore-volatile", "bin/busybox"):
        require(modes.get(name) == 0o100755 and files[name], f"Missing executable {name}")
    if b"/bin/verify-images" in files["j72t-preinit"] or "bin/verify-images" in files:
        verifier = hashlib.sha256(files.get("bin/verify-images", b"")).hexdigest()
        restore = hashlib.sha256(files["restore-volatile"]).hexdigest()
        require(modes.get("bin/verify-images") == 0o100755 and
                (verifier, restore) in ((FAST_VERIFIER, ORIGINAL_RESTORE),
                                        (VOLATILE_VERIFIER, FAST_RESTORE)) and
                files["j72t-preinit"].count(b"\n/bin/verify-images /images.sha256\n") == 1,
                "Unexpected accelerated image verification")
    for name in ("storage/nvme-core.ko", "storage/nvme.ko"):
        require(modes.get(name) == 0o100600 and files[name], f"Missing storage module {name}")
    mounts = files.get("fstab.j72t", b"").splitlines()
    expected = []
    for i, part in enumerate(("system", "vendor", "data", "metadata")):
        options = "ro,noload" if i < 2 else "noatime,nosuid,nodev"
        expected.append(f"/dev/block/loop{i} /{part} ext4 {options} wait,first_stage_mount".encode())
    require(mounts == expected, "Unexpected first-stage loop mounts")
    check_template(files, "data", 384)
    check_template(files, "metadata", 32)
    print("PASS kernel, bound initrd, loop mount policy and volatile data/metadata templates")
    return hashes, files, offset + size + len(initrd) + (2 << 20)


def check_archive(path, kernel_sha, initrd_sha):
    tree_pin = STATIC_DTB
    if kernel_sha == DEV_KERNEL or initrd_sha == DEV_INITRD:
        require((kernel_sha, initrd_sha) == (DEV_KERNEL, DEV_INITRD), "Mixed development profile")
        tree_pin = DEV_DTB
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        require(len(set(names)) == len(names), "Duplicate ZIP entry")
        kernel = archive.read("bound/linux")
        hashes, files, _ = verify_inputs(kernel, archive.read("bound/initrd"), kernel_sha, initrd_sha)
        require(kernel == archive.read("pair/kernel/Image.gz"), "Kernel differs across export")
        tree = archive.read("bound/s8003-j72t.dtb")
        require(hashlib.sha256(tree).hexdigest() == tree_pin and tree == archive.read("pair/kernel/s8003-j72t.dtb"),
                "Unexpected J72t static device tree")
        print("Static tree matches the known template. Its zero-length RAM and NVMe ranges are unusable as-is.")
        require(files["images.sha256"] == archive.read("bound/images.sha256"), "Manifest differs across export")
        require(files["init"] == archive.read("pair/init") == archive.read("pair/first-stage-inputs/android-init.input"),
                "First-stage init differs across export")
        for module in ("nvme-core.ko", "nvme.ko"):
            paths = [n for n in names if n.startswith("pair/first-stage-inputs/early-storage/")
                     and n.endswith("/" + module)]
            require(len(paths) == 1 and files["storage/" + module] == archive.read(paths[0]),
                    f"{module} differs across export")
        print("PASS exported first-stage init and both NVMe modules match the ramdisk")
        for name in PARTS:
            with archive.open("pair/" + name) as stream:
                verify_image(stream, hashes[name], name)
    print("Archive only. Live device tree, partition identity and recovery remain unchecked.")


def ranges(data):
    require(data and len(data) % 16 == 0, "Invalid device-tree range length")
    out = []
    for start, size in struct.iter_unpack(">QQ", data):
        require(size and start + size <= 1 << 64, "Empty or overflowing memory range")
        out.append((start, start + size))
    return out


def root_nodes(blob):
    # On the live J72t tree fdtget 1.8.1 -l stops at /chosen. Walk the
    # validated original instead of accepting partial output or rewriting it.
    data = Path(blob).read_bytes()
    lib = ctypes.CDLL("libfdt.so.1")
    lib.fdt_check_full.argtypes = (ctypes.c_char_p, ctypes.c_size_t)
    require(lib.fdt_check_full(data, len(data)) == 0, "Invalid boot FDT")
    lib.fdt_get_name.restype = ctypes.c_char_p
    nodes = []
    offset = lib.fdt_first_subnode(data, 0)
    while offset >= 0:
        name = lib.fdt_get_name(data, offset, None)
        require(name and b"/" not in name, "Invalid boot FDT child name")
        nodes.append(name.decode("ascii"))
        offset = lib.fdt_next_subnode(data, offset)
    require(offset == -1 and len(nodes) == len(set(nodes)), "Invalid boot FDT root children")
    return nodes


def boot_properties(blob):
    # ARM64 file handoff starts with initial_boot_params. The live tree alone
    # does not show whether the bootloader supplied the same reservations.
    def get(*args):
        return subprocess.check_output(["fdtget", *args], text=True, timeout=10).split()

    def prop(node, field):
        return bytes(int(v, 16) for v in get("-t", "bx", str(blob), "/" + node, field))

    banks = [node for node in root_nodes(blob) if node.startswith("memory@")]
    return memory_properties(banks, lambda node: get("-p", str(blob), "/" + node), prop)


def memory_banks(dt, original):
    banks = [bank.name for bank in dt.glob("memory@*")]
    props = memory_properties(banks, lambda node: (p.name for p in (dt / node).iterdir()),
                              lambda node, name: (dt / node / name).read_bytes())
    require(props == original, "Boot and live device-tree memory or board properties differ")
    require(all(props[prefix + field] == struct.pack(">I", 2)
                for prefix in ("", "reserved-memory/") for field in ("#address-cells", "#size-cells"))
            and props["reserved-memory/ranges"] == b"", "Unexpected memory address encoding")
    require(all(props[bank + "/device_type"] == b"memory\0" for bank in banks), "Invalid RAM node")
    handle = props[HMB + "/phandle"]
    require(props[PCIE + "/compatible"].split(b"\0")[0] == b"apple,s8003-pcie"
            and len(handle) == 4 and 0 < int.from_bytes(handle, "big") < 0xffffffff
            and props[PCIE + "/apple,nvme-hmb"] == handle, "Invalid J72t PCIe NVMe reservation link")
    require(props["compatible"].split(b"\0")[:2] == [b"apple,j72t", b"apple,s8003"],
            "Wrong iPad board or SoC")
    ram = sorted(span for bank in banks for span in ranges(props[bank + "/reg"]))
    require(ram and all(a[1] <= b[0] for a, b in zip(ram, ram[1:])), "Missing or overlapping RAM banks")
    require(props[HMB + "/no-map"] == b"", "Invalid NVMe no-map property")
    regions = ranges(props[HMB + "/reg"])
    require(len(regions) == 1, "Unexpected NVMe reservation count")
    start, end = regions[0]
    require(start > 0 and end - start == 18 << 20 and all(b <= start or a >= end for a, b in ram),
            "Invalid 18 MiB NVMe reservation or overlap with RAM")
    return ram


def check_memory(dt, needed, original):
    ram = memory_banks(dt, original)
    require(any(b - ((a + 0x1fffff) & ~0x1fffff) >= needed for a, b in ram),
            "No RAM bank large enough for kernel, initrd and device tree")
    print("PASS J72t/S8003, NVMe reservation and RAM bank capacity only")


def orchard_namespace(blocks):
    parents = [p.name for p in blocks.glob("nvme0n[1-7]") if (p / "nsid").read_text().strip() == "1"]
    require(len(parents) == 1, "Missing or ambiguous NVMe namespace 1")
    disk = parents[0]
    expected = {"nvme0n" + str(i) for i in range(1, 8)} | {disk + "p" + str(i) for i in range(1, 4)}
    require({node.name for node in blocks.glob("nvme*")} == expected, "Unexpected NVMe layout")
    return disk


def check_layout(blocks):
    partition = blocks / (orchard_namespace(blocks) + "p3")
    require("PARTNAME=omarchy-a" in (partition / "uevent").read_text().splitlines()
            and (partition / "start").read_text().strip() == "94799872"
            and (partition / "size").read_text().strip() == "155199488",
            "Wrong Omarchy partition name, start or length")
    major, minor = (partition / "dev").read_text().strip().split(":")
    return int(major), int(minor)


def check_binding(superblock, binding):
    require(len(superblock) == 1024 and superblock[56:58] == b"\x53\xef", "Missing Omarchy ext4 header")
    require(hashlib.sha256(superblock[104:120]).hexdigest().encode() == binding.strip(),
            "Omarchy partition binding mismatch")


def check_storage(root, binding):
    major, minor = check_layout(Path("/sys/class/block"))
    device = os.makedev(major, minor)
    require(root.is_dir() and not root.is_symlink() and root.stat().st_dev == device,
            "Images must be on the expected Omarchy partition")
    # Only inspect the primary superblock. A live mounted root can be dirty.
    # The boot-time guard separately requires a clean offline filesystem.
    path = Path("/dev") / (orchard_namespace(Path("/sys/class/block")) + "p3")
    with path.open("rb", buffering=0) as disk:
        info = os.fstat(disk.fileno())
        require(stat.S_ISBLK(info.st_mode) and info.st_rdev == device, "Unexpected partition device")
        disk.seek(1024)
        check_binding(disk.read(1024), binding)
    print("PASS NVMe layout and private Omarchy filesystem binding")
    return device


def check_handoff(proc=Path("/proc"), sysroot=Path("/sys")):
    with gzip.open(proc / "config.gz", "rt") as stream:
        config = stream.read().splitlines()
    require("CONFIG_KEXEC_FILE=y" in config and (proc / "sys/kernel/kexec_load_disabled").read_text().strip() == "0",
            "File handoff unavailable")
    state = sysroot / "kernel/kexec/loaded"
    if not state.exists():
        state = sysroot / "kernel/kexec_loaded"
    require(state.read_text().strip() == "0", "Another kernel is already staged")
    require(shutil.which("kexec"), "Missing kexec utility")


BASE_PREINIT = "204f1bcbd136d3124b23fad99343d77d7d91217923622de182b5070e5b5b3a72"
SERIAL_PREINIT = "613230a263a92564748200bde7abd9391d66fbce4f2d09a09a46979de39e1c12"
USB_PREINIT = "76eea3a6e8e9f962a2e9627267ed52ab3a6ba55e015e1ac73c3fa30f8f984434"
TRACE_PREINIT = "31fd01c7852184b5534bac24e90b575fdf12f86d0d5d4a6fada664cc2b915162"
FAST_PREINIT = "4707b52485d8e51e5a202fe270bd656934a37ea694a222f008363d6de0223461"
STORAGE_PREINIT = "2e30cc23d9d11c4304645f16cae713cfaef569e7c57ae5c941cf9b74640619a3"
HANDOFF_PREINIT = "ade2613c6d38ed669c54df6fd87238efccffed07e73c663517c4bb6af835661e"
RECOVERY_PREINIT = "6ec55481e1e0ab056cd83ae5d62d6a8be1cc9acfaa549d9c26322c07f4a68f78"
FAST_VERIFIER = "f02c0e9afed2c161a88292b4285908dbdac962afa7bc1bf91bac819e5b281183"
VOLATILE_VERIFIER = "6e3a6cfe80874b535f7f3e83d7cdcbc92b4371008ef8d57fc7d85c96977f53cd"
ORIGINAL_RESTORE = "ab947e7b962ae4768395181260b3e4d806bafc25e550a9f7800464aa2e54731e"
FAST_RESTORE = "8a54be7a94a1036be8785fbad4ac4925fe2d71e17cc1ed7be24e771275ad8d46"


def stage_name(hashes):
    require(re.fullmatch("[0-9a-f]{64}", hashes["system.img"]), "Invalid system digest")
    name = "j72t-android-stage-" + hashes["system.img"][:8]
    if hashes["system.img"] == "5a8935f7c48250e65c362e7b33e062870f3a35d2e1ef2145f644b4015259bfae":
        if hashes["vendor.img"] != "c9700ebe1593d5c888fbe0347a6203b5174db5d8af4a951a53c6ba63f201a439":
            require(re.fullmatch("[0-9a-f]{64}", hashes["vendor.img"]), "Invalid vendor digest")
            name += "-" + hashes["vendor.img"][:8]
    return name


def image_root(script, hashes):
    if b"j72t-android-stage-" not in script:
        return Path("/j72t-android")
    name = stage_name(hashes)
    if hashlib.sha256(script).hexdigest() == "b60da734fe5ce53de3a53c5db9cf52d3159b7b8f4e79591f7f16c0e88f5fc219":
        require(hashes == {
            "system.img": "65f9956e2abb3115c7c4b9b95f9e715f8208dd1bc3b1522aaf0e567104bc2f91",
            "vendor.img": "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad",
        } and script.count(name.encode()) == 4, "Unexpected H4 launch image")
        return Path("/") / name
    if hashlib.sha256(script).hexdigest() in {
        "d4e4d09b62c4b79d5427ef4cdfca6d89e381f68ea20eb30accde4ddc642efc48",
        "719392642b7d93a98dbef63a8d60a309fd2e16d61deff6fd0e9f8b7a35ca4cc6",
        "f90d4941e6869946fc869d18961d63b84859e8f7cba95183bea45003f323bd43",
    }:
        require(hashes == {
            "system.img": "ef78dcf8b103b7d1103d892acce0c7a4e282a580db9ecb6eb2df3b2dbb8eb969",
            "vendor.img": "8aefed483b76bc23e75d1df80025a9ee9fb39cc7c013a138c6b5a1ce38debbad",
        } and script.count(name.encode()) == 4, "Unexpected ADBE image")
        return Path("/") / name
    if hashlib.sha256(script).hexdigest() == "c93f1461f9bdee169f692dfb97cea5f4770a9cf2f14e62227a48bc9ae368418e":
        require(hashes == {
            "system.img": "d2c6a2bc9985e4d3f4a0b2466d770f1236802e9baef790b6d30eb75ed837f9de",
            "vendor.img": "c7f9a3e98417bf7db94bfbea390226de6f242ca01b8ae7a6dd730c1a9cd233cc",
        } and script.count(name.encode()) == 4, "Unexpected USB service image")
        return Path("/") / name
    if hashlib.sha256(script).hexdigest() in {
        "608497ac44893f0a5f2714818f26dfca3097d1104d193442e8384b7bd7bfec27",
        "17ba391f17f41aec603c78669eae9ce9898acc24c5d947175fa5945c39c93371",
    }:
        require(hashes == {
            "system.img": "205e0e30e0a8f43e5ce04c7c9191dd363ce0d734131c5ce2bcb40618500eaa98",
            "vendor.img": "a0e2080690a287486a0efb79f28e3ee866bbde60261c9b7f11df506b8059318a"
        } and script.count(name.encode()) == 4, "Unexpected firmware pair")
        return Path("/") / name
    if hashlib.sha256(script).hexdigest() == "2cf2ce748b066ecd358e40d3a55d1dd5e2c17fedaa35a857c26382bc1264b354":
        require(hashes == {
            "system.img": "3c384513b00500424c0ac21b5a2a78e03db0d2c05bf8a76b0ddb0ae1e13a1076",
            "vendor.img": "bfa87c5c9b349a42725480148fbb64a24789a71bb5cd5c2db5998e54938b7a45"
        } and script.count(name.encode()) == 4, "Unexpected cleanup pair")
        return Path("/") / name
    original = script.replace(name.encode(), b"j72t-android")
    require(script.count(name.encode()) == 4 and hashlib.sha256(original).hexdigest() in
            (BASE_PREINIT, SERIAL_PREINIT, USB_PREINIT, TRACE_PREINIT, FAST_PREINIT, STORAGE_PREINIT,
             HANDOFF_PREINIT, RECOVERY_PREINIT),
            "Unexpected staged first stage")
    return Path("/") / name


def orchard_ram_conflicts(sysroot=Path("/sys")):
    """Read-only comparison with Orchard 0.4.5 orchard-warm-restart.c."""
    controllers = sysroot / "class/nvme"
    modules = sysroot / "module"
    require(controllers.is_dir() and modules.is_dir(), "Missing NVMe or module inventory")
    conflicts = sorted(p.name for p in controllers.iterdir() if re.fullmatch(r"nvme[0-9]+", p.name))
    conflicts.extend(name for name in ("powervr", "apple_vxd", "apple_aop") if (modules / name).exists())
    return conflicts


def report_orchard_ram():
    conflicts = orchard_ram_conflicts()
    if conflicts:
        print("Orchard RAM-session restart prerequisites unmet: " + ", ".join(conflicts))
        print("Keep root storage online. Installed-system handoff needs separate validation.")
    else:
        print("No listed Orchard RAM-session conflicts detected. Handoff remains unverified.")
    return conflicts


def check_restart_source(conflicts):
    require(not conflicts, "Image checks passed, but Orchard's RAM restart does not support "
            "these active devices: " + ", ".join(conflicts) +
            ". Keep the root disk online. Use a fresh boot for this trial.")


def check_live(kernel_sha, initrd_sha):
    dt = Path("/proc/device-tree")
    require(dt.is_dir(), "No live device tree. For an offline check use --archive")
    conflicts = report_orchard_ram()
    check_handoff()
    for name in ("linux", "initrd"):
        require(not Path(name).is_symlink() and Path(name).is_file(), f"Expected regular {name}")
    hashes, files, needed = verify_inputs(Path("linux").read_bytes(), Path("initrd").read_bytes(),
                                          kernel_sha, initrd_sha)
    check_memory(dt, needed, boot_properties("/sys/firmware/fdt"))
    root = image_root(files["j72t-preinit"], hashes)
    device = check_storage(root, files["omarchy.uuid.sha256"])
    for name in PARTS:
        path = root / name
        require(not path.is_symlink() and path.is_file(), f"Expected regular {name}")
        with path.open("rb") as stream:
            require(os.fstat(stream.fileno()).st_dev == device, f"Wrong filesystem for {name}")
            verify_image(stream, hashes[name], name)
    print("No kernel loaded. Boot-time write protection and recovery still require verification.")
    # Image integrity is independent of the outgoing kernel's ability to
    # hand devices over. Never report a successful restart check on NVMe.
    check_restart_source(conflicts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--orchard-ram-status", action="store_true",
                        help="Only report active controllers and drivers relevant to Orchard RAM restart")
    parser.add_argument("--archive", type=Path, help="Verify the private startup ZIP without accessing a device")
    parser.add_argument("--linux-sha256", default=LINUX, help="Independently trusted compressed kernel digest")
    parser.add_argument("--initrd-sha256", default=INITRD, help="Independently trusted bound ramdisk digest")
    args = parser.parse_args()
    try:
        if args.orchard_ram_status:
            if args.archive:
                parser.error("Choose a live inventory or an archive check")
            raise SystemExit(1 if report_orchard_ram() else 0)
        if args.archive:
            check_archive(args.archive, args.linux_sha256, args.initrd_sha256)
        else:
            check_live(args.linux_sha256, args.initrd_sha256)
    except (ValueError, OSError, EOFError, KeyError, zipfile.BadZipFile, subprocess.SubprocessError) as exc:
        raise SystemExit(f"BLOCK {exc}") from exc
