"""Mutate copies of the bound J72t template to exercise display preflight."""
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile

display = runpy.run_path(str(Path(__file__).with_name("check-h4-display-tree.py")))
FB = "/chosen/framebuffer@0"
HMB = "/reserved-memory/nvme-hmb@0"
TOUCH, PIPE, GPU = (display[key] for key in ("TOUCH", "PIPE", "GPU"))


def put(blob, path, key, *args):
    kind = "s" if args and isinstance(args[0], str) else "x"
    values = [v if kind == "s" else format(v, "x") for v in args]
    subprocess.run(["fdtput", "-t", kind, blob, path, key, *values], check=True)


def synthetic(source):
    # These are fictitious, disjoint ranges. The fixture is never a boot artifact.
    with tempfile.TemporaryDirectory() as scratch:
        blob = Path(scratch) / "display-test.dtb"
        blob.write_bytes(source.read_bytes())
        put(blob, HMB, "reg", 8, 0x20000000, 0, 18 << 20)
        put(blob, "/memory@800000000", "reg", 8, 0, 0, 0x20000000)
        put(blob, FB, "reg", 8, 0x22000000, 0, 12 << 20)
        put(blob, FB, "width", 1536)
        put(blob, FB, "height", 2048)
        put(blob, FB, "stride", 6144)
        put(blob, FB, "format", "x8r8g8b8")
        put(blob, FB, "status", "okay")
        return blob.read_bytes()


def check(source):
    display["check"](source, runtime=False)
    active = synthetic(source)
    with tempfile.TemporaryDirectory() as tmp:
        blob = Path(tmp) / "test.dtb"

        def reject(expected):
            try:
                display["check"](blob, runtime=True)
            except ValueError as exc:
                if expected in str(exc):
                    return
                raise
            raise AssertionError("Accepted invalid " + expected)

        blob.write_bytes(active)
        display["check"](blob, runtime=True)
        tests = (
            ("/", "compatible", ("apple,j71t", "apple,s8003"), "J72t"),
            (PIPE, "status", ("disabled",), "Disabled controller"),
            (PIPE, "backlight", (0,), "backlight"),
            (PIPE, "power-domains", (0, 1), "power retention"),
            (PIPE + "/scanout", "iommus", (1, 2), "scanout routing"),
            (TOUCH, "pinctrl-1", (0,), "display-sync pin"),
            (TOUCH, "firmware-name", ("apple/j71t-fwstart.z2fw",), "firmware"),
            (TOUCH, "touchscreen-size-y", (1536,), "axes"),
            (TOUCH, "touchscreen-inverted-x", (), "axes"),
            (GPU, "firmware-name", ("apple/gfx-s8000.bin",), "firmware"),
            (FB, "status", ("disabled",), "enabled boot framebuffer"),
            (FB, "height", (1536,), "geometry"),
            (FB, "format", ("a8r8g8b8",), "format"),
            (FB, "stride", (6208,), "stride"),
            (FB, "reg", (8, 0x22000000, 0, (12 << 20)-1), "storage"),
            (FB, "reg", (8, 0x22000004, 0, 12 << 20), "storage"),
            (FB, "reg", (0xffffffff, 0xffffffc0, 0, 12 << 20), "storage"),
            (FB, "reg", (8, 0x1fffffc0, 0, 12 << 20), "overlaps"),
            (FB, "memory-region", (0xffff,), "reservation"),
            (HMB, "reg", (0, 0, 0, 0), "NVMe buffer"),
        )
        for node, name, args, problem in tests:
            blob.write_bytes(active)
            put(blob, node, name, *args)
            reject(problem)
        blob.write_bytes(active)
        put(blob, FB, "memory-region", display["Tree"](blob).handle(HMB))
        reject("overlaps")
        blob.write_bytes(active)
        region = "/reserved-memory/scanout@822000000"
        subprocess.run(["fdtput", "-c", blob, region], check=True)
        put(blob, region, "phandle", 0xff0)
        put(blob, region, "reg", 8, 0x22000000, 0, 12 << 20)
        put(blob, FB, "memory-region", 0xff0)
        put(blob, FB, "reg", 0, 0, 0, 0)
        display["check"](blob, runtime=True)
        second = "/chosen/framebuffer@1"
        subprocess.run(["fdtput", "-c", blob, second], check=True)
        put(blob, second, "compatible", "simple-framebuffer")
        reject("enabled boot framebuffer")
        blob.write_bytes(active[:-16])
        reject("Malformed")
        print("PASS synthetic direct and reserved framebuffer descriptions and", len(tests)+3,
              "rejection controls")
        print("LIMIT Synthetic device tree only. No live display access.")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Expected J72t template DTB")
    check(Path(sys.argv[1]))
