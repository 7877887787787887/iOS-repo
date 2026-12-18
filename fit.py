"""Build a standard U-Boot FIT containing a Linux kernel, DTB and initramfs."""

import hashlib
import struct


def flatten_tree(root):
    """Encode the FIT as a version 17 Flattened Device Tree."""
    structure = bytearray()
    strings = bytearray()
    offsets = {}

    def aligned(data):
        structure.extend(data)
        structure.extend(bytes(-len(data) % 4))

    def emit_node(name, contents):
        structure.extend(struct.pack(">I", 1))  # FDT_BEGIN_NODE
        aligned(name.encode("ascii") + b"\0")
        for key, value in contents.items():
            if isinstance(value, dict):
                continue
            if key not in offsets:
                offsets[key] = len(strings)
                strings.extend(key.encode("ascii") + b"\0")
            structure.extend(struct.pack(">3I", 3, len(value), offsets[key]))  # FDT_PROP
            aligned(value)
        for key, value in contents.items():
            if isinstance(value, dict):
                emit_node(key, value)
        structure.extend(struct.pack(">I", 2))  # FDT_END_NODE

    emit_node("", root)
    structure.extend(struct.pack(">I", 9))  # FDT_END
    reserve_map = bytes(16)
    struct_offset = 40 + len(reserve_map)
    strings_offset = struct_offset + len(structure)
    header = struct.pack(
        ">10I", 0xD00DFEED, strings_offset + len(strings), struct_offset,
        strings_offset, 40, 17, 16, 0, len(strings), len(structure),
    )
    return header + reserve_map + structure + strings


def make_fit(kernel, dtb, initramfs, *, name, load_address):
    def string(value):
        return value.encode("ascii") + b"\0"

    def image(data, title, kind):
        return {
            "description": string(title),
            "type": string(kind),
            "arch": string("arm"),
            "compression": string("none"),
            "data": data,
            "hash-1": {"algo": string("sha256"), "value": hashlib.sha256(data).digest()},
        }

    kernel_node = image(kernel, "ARM Linux zImage", "kernel")
    address = struct.pack(">I", load_address)
    kernel_node.update(os=string("linux"), load=address, entry=address)
    ramdisk_node = image(initramfs, "Alpine RAM filesystem", "ramdisk")
    ramdisk_node["os"] = string("linux")
    return flatten_tree({
        "description": string(name),
        "#address-cells": struct.pack(">I", 1),
        "timestamp": struct.pack(">I", 0),  # Reproducible timestamp accepted by U-Boot.
        "images": {
            "linux": kernel_node,
            "alpine": ramdisk_node,
            "board": image(dtb, "Board device tree", "flat_dt"),
        },
        "configurations": {
            "default": string("ram-boot"),
            "ram-boot": {
                "description": string(name),
                "kernel": string("linux"),
                "fdt": string("board"),
                "ramdisk": string("alpine"),
            },
        },
    })
