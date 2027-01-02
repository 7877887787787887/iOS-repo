"""Check the J72t display and touch wiring and the bootloader's framebuffer handoff."""
import argparse
import ctypes as ct
from pathlib import Path
import struct

PIPE = "/soc/display-controller@206200000"
TOUCH = "/soc/spi@20a08c000/touchscreen@0"
DART = "/soc/iommu@206304000"
GPU = "/soc/gpu@201000000"
PM = "/soc/power-management@20e000000/"
PINS = "/soc/pinctrl@20f100000/"
WIDTH, HEIGHT, PITCH = 1536, 2048, 6144


def require(ok, message):
    if not ok:
        raise ValueError(message)


class Tree:
    """Use the same libfdt as check-ram-boot. Never write a runtime tree."""

    def __init__(self, path):
        self.data = path.read_bytes()
        lib = self.lib = ct.CDLL("libfdt.so.1")
        buf, integer = ct.c_char_p, ct.c_int
        lib.fdt_check_full.argtypes = [buf, ct.c_size_t]
        require(lib.fdt_check_full(self.data, len(self.data)) == 0, "Malformed display tree")
        lib.fdt_path_offset.argtypes = [buf, buf]
        lib.fdt_first_subnode.argtypes = [buf, integer]
        lib.fdt_next_subnode.argtypes = [buf, integer]
        lib.fdt_node_offset_by_phandle.argtypes = [buf, ct.c_uint32]
        lib.fdt_getprop.argtypes = [buf, integer, buf, ct.POINTER(integer)]
        lib.fdt_getprop.restype = ct.c_void_p
        lib.fdt_parent_offset.argtypes = [buf, integer]

    def node(self, path):
        if type(path) is int:
            require(path >= 0, "Invalid node offset")
            return path
        result = self.lib.fdt_path_offset(self.data, path.encode("ascii"))
        require(result >= 0, "Missing node " + path)
        return result

    def children(self, path):
        i = self.lib.fdt_first_subnode(self.data, self.node(path))
        while i >= 0:
            yield i
            i = self.lib.fdt_next_subnode(self.data, i)
        require(i == -1, "Malformed child list")

    def prop(self, node, name):
        n = ct.c_int()
        value = self.lib.fdt_getprop(self.data, self.node(node), name.encode("ascii"), ct.byref(n))
        if not value:
            require(n.value == -1, "Unreadable property " + name)
            return None
        require(0 <= n.value <= len(self.data), "Bad property length")
        return ct.string_at(value, n.value)

    def cells(self, node, name):
        raw = self.prop(node, name)
        require(raw and len(raw) % 4 == 0, "Invalid cells for " + name)
        return struct.unpack(">" + "I" * (len(raw)//4), raw)

    def handle(self, path):
        val, = self.cells(path, "phandle")
        require(self.lib.fdt_node_offset_by_phandle(self.data, val) == self.node(path),
                "Invalid phandle on " + path)
        return val

    def enabled(self, node):
        return self.prop(node, "status") in (None, b"ok\0", b"okay\0")

    def compatible(self, node, name):
        raw = self.prop(node, "compatible")
        return bool(raw and raw.endswith(b"\0") and name.encode("ascii") in raw.split(b"\0"))


def wiring(t):
    require((t.prop("/", "compatible") or b"").startswith(b"apple,j72t\0apple,s8003\0"), "Expected a cellular J72t with S8003")
    driver = "/soc/backlight@20e200080"
    led = "/soc/i2c@20a110000/backlight@26"
    for node, match in ((PIPE, "apple,s8000-display-pipe"), (driver, "apple,s8000-dwi-bl"),
                        (led, "ti,lp8559"), (GPU, "apple,s8003-gpu"), (TOUCH, "apple,j71t-touchscreen")):
        require(t.compatible(node, match), "Unexpected controller " + node)
        for base in (Path(node), *Path(node).parents):
            require(t.enabled(str(base)), "Disabled controller " + str(base))
    require(t.cells(PIPE, "backlight") == (t.handle(driver),)
            and t.cells(driver, "apple,led-driver") == (t.handle(led),), "Wrong backlight path")
    domains = (PM+"power-controller@802b0", PM+"power-controller@802c0")
    require(all(t.prop(d, "apple,always-on") == b"" and t.enabled(d) for d in domains)
            and t.cells(PIPE, "power-domains") == tuple(t.handle(d) for d in domains),
            "Display or eDP power retention missing")
    dart = t.handle(DART)
    scan = PIPE + "/scanout"
    require(t.compatible(DART, "apple,s8000-dart")
            and t.cells(scan, "iommus") == (dart, 0, dart, 1, dart, 2, dart, 3)
            and t.prop(scan, "apple,dart-deferred-attach") == b"", "Invalid scanout routing")
    # The Orchard driver supports direct scanout. A disabled DART in
    # the template is not evidence of an active translation domain.
    require(t.prop("/aliases", "touchscreen0") == TOUCH.encode("ascii")+b"\0"
            and t.cells(TOUCH, "touchscreen-size-x") == (WIDTH,)
            and t.cells(TOUCH, "touchscreen-size-y") == (HEIGHT,)
            and t.prop(TOUCH, "touchscreen-inverted-y") == b""
            and t.prop(TOUCH, "touchscreen-inverted-x") is None
            and t.prop(TOUCH, "touchscreen-swapped-x-y") is None, "Unexpected Z2 touch axes")
    require(t.prop(TOUCH, "pinctrl-names") == b"display-sync-active\0display-sync-inactive\0",
            "Missing Z2 display-sync states")
    for i, state in enumerate(("active", "inactive")):
        path = PINS+"touch-display-sync-"+state+"-pins"
        require(t.cells(TOUCH, f"pinctrl-{i}") == (t.handle(path),)
                and t.cells(path, "pinmux") == ((0x2004a, 0x4a)[i],), "Wrong Z2 display-sync pin")
    require(t.prop(TOUCH, "firmware-name") == b"apple/j72t-fwstart.z2fw\0"
            and t.prop(GPU, "firmware-name") == b"apple/gfx-s8003.bin\0", "Wrong touch or GPU firmware")
    return tuple(t.handle(d) for d in domains)


def framebuffer(t, domains, *, runtime):
    nodes = [n for n in t.children("/chosen") if t.compatible(n, "simple-framebuffer")]
    active = [n for n in nodes if t.enabled(n)]
    if not runtime:
        require(len(nodes) == 1 and not active and t.cells(nodes[0], "reg") == (0, 0, 0, 0)
                and t.cells(nodes[0], "power-domains") == domains,
                "Expected the unpopulated J72t framebuffer template")
        return
    require(len(active) == 1, "Need exactly one enabled boot framebuffer")
    fb, = active
    require(t.cells(fb, "width") == (WIDTH,) and t.cells(fb, "height") == (HEIGHT,)
            and t.prop(fb, "format") == b"x8r8g8b8\0", "Unsupported boot framebuffer geometry or format")
    # The kernel can adopt padded rows but requires subsequent flips to
    # have at least that pitch. The direct composer allocates 6144 bytes.
    require(t.cells(fb, "stride") == (PITCH,), "Boot stride incompatible with direct composition")
    owner = "/chosen"
    if t.prop(fb, "memory-region") is not None:
        ref, = t.cells(fb, "memory-region")
        fb = t.lib.fdt_node_offset_by_phandle(t.data, ref)
        owner = "/reserved-memory"
        require(fb >= 0 and t.lib.fdt_parent_offset(t.data, fb) == t.node(owner)
                and t.enabled(fb), "Invalid framebuffer reservation")
    require(t.cells(owner, "#address-cells") == t.cells(owner, "#size-cells") == (2,)
            and t.prop(owner, "ranges") == b"", "Unsupported framebuffer address encoding")
    reg = t.prop(fb, "reg")
    require(reg and len(reg) == 16, "Invalid framebuffer range")
    start, size = struct.unpack(">QQ", reg)
    require(start > 0 and start % 64 == 0 and size >= HEIGHT*PITCH
            and start + size <= 1 << 64, "Invalid framebuffer storage")
    # The original NVMe reservation is checked independently by check-ram-boot.
    # Neither the direct range nor a memory-region reference may alias it.
    hmb = t.prop("/reserved-memory/nvme-hmb@0", "reg")
    require(hmb and len(hmb) == 16, "Missing NVMe buffer range")
    addr, length = struct.unpack(">QQ", hmb)
    require(addr and length == 18 << 20 and addr+length <= 1 << 64, "Invalid NVMe buffer range")
    require(start+size <= addr or addr+length <= start, "Display overlaps reserved NVMe memory")


def check(path, *, runtime):
    t = Tree(path)
    framebuffer(t, wiring(t), runtime=runtime)
    print("PASS J72t panel power, backlight, display routing, Z2 axis and sync pins, GPU and touch firmware names")
    if runtime:
        print("PASS boot framebuffer description fits 1536 by 2048 direct composition")
        print("LIMIT No register, frame counter, DART state or physical scanout test")
    else:
        print("TEMPLATE bootloader must populate the disabled framebuffer before Linux starts")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", action="store_true")
    mode.add_argument("--runtime", action="store_true")
    p.add_argument("dtb", type=Path)
    args = p.parse_args()
    check(args.dtb, runtime=args.runtime)
