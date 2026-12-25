#!/usr/bin/env python3
"""Check raw J72t ext4 images and inspect the packaged SELinux policy offline."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import struct
import io
import zipfile
from collections import Counter


MANIFEST = "a98f2548cd12abda03b355f4ff28dfb2f78c6afe57a4513c2a58d569cfd0249e"
PRECOMPILED = "/etc/selinux/precompiled_sepolicy"
FW_LABEL = "vendor_j72t_firmware_file"
RULES = (
    ("kernel", "rootfs", "dir", "search"),
    ("kernel", "rootfs", "lnk_file", "read"),
    ("kernel", "vendor_file", "dir", "search"),
    ("kernel", FW_LABEL, "dir", "search"),
    ("kernel", FW_LABEL, "file", "getattr open read"),
    ("init", "vendor_modprobe", "process", "transition"),
    ("vendor_modprobe", "vendor_toolbox_exec", "file", "entrypoint execute map open read"),
    ("vendor_modprobe", "vendor_modprobe", "capability", "sys_module"),
    ("vendor_modprobe", "vendor_file", "system", "module_load"),
    ("vendor_modprobe", "vendor_file", "file", "getattr open read"),
    ("surfaceflinger", "same_process_hal_file", "file", "open read map execute"),
    *((domain, "gpu_device", "chr_file", "open read write ioctl map") for domain in (
        "surfaceflinger", "hal_graphics_composer_default", "hal_graphics_allocator_default",
        "system_server", "untrusted_app")),
)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def node(fs, path, mode, label=None):
    item = fs.get(path)
    require(stat.S_IFMT(item.inode.i_mode) == mode, "Wrong inode type " + path)
    if label:
        contexts = [attr.value.rstrip(b"\0") for attr in item.xattr if attr.name == "security.selinux"]
        require(contexts == [f"u:object_r:{label}:s0".encode()], "Wrong SELinux context " + path)
    return item


def read(fs, path, label=None):
    item = node(fs, path, stat.S_IFREG, label)
    require(item.size > 0, "Empty file " + path)
    return item.open().read()


def link(fs, path, target, label=None):
    require(node(fs, path, stat.S_IFLNK, label).link == target, "Wrong symlink " + path)


def check_loads(stream, path):
    header = stream.read(64)
    if not header.startswith(b"\x7fELF"):
        return False
    require(len(header) >= 20 and header[5] == 1, "Invalid ELF header " + path)
    if header[16:18] not in (b"\x02\0", b"\x03\0"):
        return False
    require(len(header) == 64 and header[4:7] == b"\x02\x01\x01" and header[18:20] == b"\xb7\0",
            "Expected little-endian ARM64 ELF " + path)
    table, = struct.unpack_from("<Q", header, 32)
    stride, count = struct.unpack_from("<HH", header, 54)
    require(stride == 56 and 0 < count < 4096, "Invalid ELF table " + path)
    stream.seek(0, 2)
    size = stream.tell()
    require(table + stride * count <= size, "Truncated ELF table " + path)
    stream.seek(table)
    loads = 0
    for _ in range(count):
        kind, _, offset, addr, _, length, mem, alignment = struct.unpack("<IIQQQQQQ", stream.read(stride))
        if kind == 1:
            require(length <= mem and offset + length <= size, "Invalid ELF load range " + path)
            require(alignment >= 16384 and alignment & (alignment - 1) == 0 and
                    (addr - offset) % alignment == 0, "Invalid 16 KiB ELF alignment " + path)
            loads += 1
    require(loads, "No loadable segments " + path)
    return True


def check_package(stream, path, counts, depth):
    from dissect.extfs import ExtFS
    require(depth < 5, "Unexpected package nesting " + path)
    kind = path.rsplit(".", 1)[1]
    counts[kind] += 1
    with zipfile.ZipFile(stream) as archive:
        require(len(set(archive.namelist())) == len(archive.filelist), "Duplicate ZIP member " + path)
        if kind == "capex":
            inner = io.BytesIO(archive.read("original_apex"))
            check_package(inner, path + "!original.apex", counts, depth + 1)
        elif kind == "apex":
            payload = io.BytesIO(archive.read("apex_payload.img"))
            walk_image(ExtFS(payload), path + "!", counts, depth + 1)
        else:
            for info in archive.infolist():
                if not (info.filename.startswith("lib/") and info.filename.endswith(".so")):
                    continue
                name = path + "!" + info.filename
                if not info.filename.startswith("lib/arm64-v8a/"):
                    counterpart = "lib/arm64-v8a/" + info.filename.split("/")[-1]
                    require(counterpart in archive.NameToInfo, "No ARM64 counterpart for " + name)
                    counts["other_abi"] += 1
                    continue
                require(check_loads(io.BytesIO(archive.read(info)), name), "Missing ELF " + name)
                counts["apk_lib"] += 1
                if info.compress_type == zipfile.ZIP_STORED:
                    stream.seek(info.header_offset + 26)
                    offset = info.header_offset + 30 + sum(struct.unpack("<HH", stream.read(4)))
                    require(offset % 16384 == 0, "Unaligned stored APK library " + name)
                    counts["stored"] += 1


def walk_image(fs, partition, counts, depth):
    pending = [("", fs.get("/"))]
    seen = set()
    while pending:
        prefix, folder = pending.pop()
        require(folder.inum not in seen, "Duplicate directory " + prefix)
        seen.add(folder.inum)
        for item in folder.iterdir():
            if item.filename in (".", ".."):
                continue
            path = prefix + "/" + item.filename
            if partition == "vendor" and path == "/firmware":
                continue
            if stat.S_ISDIR(item.inode.i_mode):
                pending.append((path, item))
            elif stat.S_ISREG(item.inode.i_mode) and item.size >= 4:
                if path.endswith((".apex", ".capex", ".apk")):
                    check_package(item.open(), partition + path, counts, depth)
                else:
                    counts["apex_elf" if depth else "elf"] += check_loads(item.open(), partition + path)


def check_userspace(fs, partition):
    counts = Counter()
    walk_image(fs, partition, counts, 0)
    require(counts["elf"] and counts["apex"], "Missing userspace or APEX files in " + partition)
    print("PASS", partition, "16 KiB alignment", dict(counts))


def check_elf(fs, path, label):
    data = read(fs, path, label)
    require(data[:6] == b"\x7fELF\x02\x01" and data[16:20] == b"\x03\0\xb7\0",
            "Expected ARM64 dynamic ELF " + path)


def check_firmware(system, vendor, manifest):
    require(sha(manifest) == MANIFEST, "Wrong Orchard firmware manifest")
    recipe = json.loads(manifest)
    require(recipe["device"] == "iPad6,12" and recipe["schema"] == 2, "Unexpected tablet recipe")
    node(system, "/lib", stat.S_IFDIR, "rootfs")
    link(system, "/lib/firmware", "/vendor/firmware", "rootfs")
    node(system, "/vendor", stat.S_IFDIR, "vendor_file")
    node(vendor, "/", stat.S_IFDIR, "vendor_file")
    for path in ("/firmware", "/firmware/apple", "/firmware/brcm"):
        node(vendor, path, stat.S_IFDIR, FW_LABEL)
    total = 0
    for output in recipe["outputs"]:
        path = output["destination"].removeprefix("lib")
        data = read(vendor, path, FW_LABEL)
        require(sha(data) == output["sha256"], "Wrong firmware content " + path)
        total += len(data)
    for path in ("/firmware/regulatory.db", "/firmware/regulatory.db.p7s"):
        read(vendor, path, FW_LABEL)
    print("PASS", len(recipe["outputs"]), "Orchard firmware files,", total, "bytes and labeled search path")


def check_graphics(system, vendor):
    props = read(vendor, "/build.prop").decode().splitlines()
    for key, value in (("ro.product.vendor.device", "j72t-port"), ("ro.board.platform", "s8003"),
                       ("ro.hardware.vulkan", "j72s"), ("ro.hardware.egl", "angle")):
        require([row for row in props if row.startswith(key + "=")] == [key + "=" + value],
                "Unexpected property " + key)
    check_elf(vendor, "/lib64/hw/vulkan.j72s.so", "same_process_hal_file")
    for lib in ("libEGL", "libGLESv1_CM", "libGLESv2"):
        check_elf(system, "/system/lib64/" + lib + "_angle.so", "system_lib_file")
    for name, service, label in (
        ("hwc3-drm", "android.hardware.composer.hwc3-service.drm", "hal_graphics_composer_default_exec"),
        ("allocator", "android.hardware.graphics.allocator-service.minigbm", "hal_graphics_allocator_default_exec"),
    ):
        path = "/bin/hw/" + service
        check_elf(vendor, path, label)
        rc = read(vendor, "/etc/init/" + name + ".rc").decode()
        require(re.search(r"^service \S+ /vendor" + re.escape(path) + r"$", rc, re.M),
                "Missing service " + service)
    print("PASS native Vulkan, system ANGLE, DRM composer and allocator inputs")


def check_startup(system, vendor):
    link(vendor, "/bin/modprobe", "toolbox", "vendor_file")
    check_elf(vendor, "/bin/toolbox", "vendor_toolbox_exec")
    rc = read(vendor, "/etc/init/init.j72s.modules.rc").decode()
    require("on init\n    exec_start vendor.j72s-modules\n" in rc and
            "service vendor.j72s-modules /vendor/bin/modprobe -b -s --all=/vendor/lib/modules/modules.load\n" in rc
            and "    seclabel u:r:vendor_modprobe:s0\n" in rc, "Unexpected driver startup service")
    names = read(vendor, "/lib/modules/modules.load", "vendor_file").decode().split()
    require({"powervr.ko", "apple_z2.ko", "brcmfmac.ko", "hci_uart.ko", "clk-apple-nco.ko",
             "snd-soc-apple-s8000-mca.ko"} <= set(names), "Missing tablet startup drivers")
    require(names.index("clk-apple-nco.ko") < names.index("snd-soc-apple-s8000-mca.ko"),
            "Audio clock must precede MCA")
    for name in names:
        require(re.fullmatch(r"[\w-]+\.ko", name), "Invalid startup driver name")
        read(vendor, "/lib/modules/" + name, "vendor_file")
    for part in ("system_ext", "product"):
        link(system, "/" + part, "/system/" + part)
    for prefix, folder in (("plat", "/system"), ("system_ext", "/system/system_ext"),
                           ("product", "/system/product")):
        name = prefix + "_sepolicy_and_mapping.sha256"
        value = read(system, folder + "/etc/selinux/" + name)
        require(re.fullmatch(rb"[a-f0-9]{64}\n?", value) and value == read(vendor, PRECOMPILED + "." + name),
                "Policy mapping mismatch " + prefix)
    print("PASS", len(names), "startup entries, modprobe path and three policy digest pairs")
    return read(vendor, PRECOMPILED, "vendor_configs_file")


def check_rules(path, expected):
    from setools import SELinuxPolicy, TERuleQuery
    require(sha(path.read_bytes()) == expected, "Different binary policy")
    policy = SELinuxPolicy(str(path))
    for source, target, kind, wanted in RULES:
        grants = set()
        for rule in TERuleQuery(policy, ruletype=["allow"], source=source, target=target, tclass=[kind]).results():
            if rule.enabled():
                grants.update(rule.perms)
        missing = set(wanted.split()) - grants
        require(not missing, f"Missing allow rule for {source} {target} {kind} {sorted(missing)}")
    print("PASS", len(RULES), "allow-rule checks in SELinux policy version", policy.version)
    print("Static checks only. Actual boot, permission decisions and GPU operations remain untested.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    images = modes.add_parser("images")
    for name in ("system", "vendor", "recipe", "policy-out"):
        images.add_argument("--" + name, type=Path, required=True)
    rules = modes.add_parser("policy")
    rules.add_argument("file", type=Path)
    rules.add_argument("--sha256", required=True)
    args = parser.parse_args()
    if args.mode == "policy":
        check_rules(args.file, args.sha256)
        return
    from dissect.extfs import ExtFS
    with args.system.open("rb") as system, args.vendor.open("rb") as vendor:
        s, v = ExtFS(system), ExtFS(vendor)
        check_firmware(s, v, args.recipe.read_bytes())
        check_graphics(s, v)
        check_userspace(v, "vendor")
        check_userspace(s, "system")
        policy = check_startup(s, v)
    with args.policy_out.open("xb") as output:
        output.write(policy)
    print("Private binary policy SHA-256", sha(policy))


if __name__ == "__main__":
    main()
