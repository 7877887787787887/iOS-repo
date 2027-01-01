"""Build and check opt-in SurfaceFlinger scheduling profiles for the timed J72t VM."""
import argparse
import gzip
import hashlib
import os
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import zlib

HERE = Path(__file__).resolve().parent
tools = runpy.run_path(str(HERE / "prepare-h4-mapper-vm.py"))
graphics = runpy.run_path(str(HERE / "audit-graphics-services.py"))
reader = runpy.run_path(str(HERE / "read-vm-logd.py"))
require, digest = tools["require"], tools["digest"]

# Every test starts with the same instrumented VKMS module and trial 622 system.
BASE_GUEST = "9e3a1301be80199c5ef2f5c829469433914145d6d7bb3e99899e54fe89a0d4da"
TIMED = "50aa5d355c0f6958a848f976bc283aa9a41af69b43403ba0426cbcf23315cf47"
SYSTEM = "6432d7bb62bdaa78a1957f66f82d1f8eb705e22af05c95729455163849498083"
SETTINGS = {
    "control": {},
    "duration": {"debug.sf.use_phase_offsets_as_durations": "true", "debug.sf.late.sf.duration": "30000000"},
    "pace": {"debug.sf.enable_gl_backpressure": "false"},
    "phase": {"ro.surface_flinger.vsync_sf_event_phase_offset_ns": "8000000"},
}
# SHA-256 of the standalone vendor image and matching timed guest ramdisk.
PINS = {
    "control": (tools["VENDOR"], TIMED),
    "duration": ("5c2688718a169e31c768561c1d5303d8efa27a6ec5cc876a814de0cf1cbf5195",
                 "87acde6310c1fbd44495d8565fef84f1e923e910a407ca248c693e60184d675f"),
    "pace": ("86e2d9bbc5117dea91a3388f3ecffd77edffae311b4aafc21cc10b7e47307482",
             "d1545b952faa8237bad789b202247a93d2fd61f1b89826b1bcc39d95dc20e047"),
    "phase": ("8d02162356860bae6d24b51b2c416de59a314ccdc1ab3e17cc5a0c7228223885",
              "bfdd8b9e5b8706aeb2e9c6495e5eced1f8e8a721b8e91f0cd2ddec80573b2830"),
}


def instrument(guest, module, output):
    require(not os.path.lexists(output), "Use a new timed VM guest path")
    require(os.environ.get("J72T_VM_PANEL_TIMING") == "1" and
            os.environ.get("J72T_VM_PREFETCH", "0") == "0", "Enable only the timed VM panel")
    panel = runpy.run_path(str(HERE / "derive-h4-panel.py"))
    source = tools["verified"](guest, 16838449, BASE_GUEST)
    driver = tools["verified"](module, 121024, panel["TIMED_PANEL"])
    timed = panel["replace_driver"](source, driver)
    require(digest(timed) == TIMED, "Unexpected timed guest")
    with output.open("xb") as stream:
        stream.write(timed)
    print("PASS timed VM guest", TIMED)


def manifest(vendor):
    return f"{SYSTEM}  system.img\n{vendor}  vendor.img\n".encode()


def properties(data, profile):
    require(digest(data) == tools["PROP"], "Unexpected VM vendor properties")
    extra = b"".join(f"{key}={value}\n".encode() for key, value in SETTINGS[profile].items())
    require(all(key.encode() not in data for key in SETTINGS[profile]), "Duplicate scheduling setting")
    return data + extra


def ramdisk(blob, profile):
    require(digest(blob) == TIMED, "Expected the timed trial 622 ramdisk")
    stream = zlib.decompressobj(31)
    stream.decompress(blob)
    require(stream.eof and stream.unused_data, "Missing guest ramdisk overlay")
    raw = gzip.decompress(stream.unused_data)
    old = tools["VENDOR"].encode()
    new, expected = PINS[profile]
    require(raw.count(old) == 1 and raw.count(SYSTEM.encode()) == 1, "Wrong image bindings")
    result = blob
    if profile != "control":
        result = blob[:-len(stream.unused_data)] + gzip.compress(raw.replace(old, new.encode()), 6, mtime=0)
    require(digest(result) == expected, "Unexpected updated ramdisk")
    return result


def build(vendor, guest, profile, output):
    require(not os.path.lexists(output), "Use a new VM output directory")
    require(guest.is_file() and not guest.is_symlink() and guest.stat().st_size <= 32 << 20,
            "Expected a regular timed guest image")
    init = ramdisk(guest.read_bytes(), profile)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "guest"
        stage.mkdir(mode=0o700)
        image = stage / "vendor.img"
        image.write_bytes(tools["verified"](vendor, 192 << 20, tools["VENDOR"]))
        original = tools["debug"](image, "cat /build.prop")
        data = properties(original, profile)
        if original != data:
            tools["replace"](image, "/build.prop", tools["PROP"], data, b"object_r:vendor_file:s0",
                             same_blocks=True)
        subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        with image.open("rb") as f:
            result = hashlib.file_digest(f, "sha256").hexdigest()
        require(result == PINS[profile][0], "Unexpected vendor readback")
        (stage / "images.sha256").write_bytes(manifest(result))
        (stage / "guest.gz").write_bytes(init)
        stage.rename(output)
    print("PASS VM profile", profile, "vendor", result)


def confirm(mem, key, value):
    """Ignore bare strings. Accept repeated captures only when entire pages agree."""
    page_size = graphics["PAGE"]
    unique = None
    for pos in reader["literal_offsets"](mem, key + b"\0", 96):
        begin = (pos-96) // page_size * page_size
        page = mem[begin:begin+page_size]
        if graphics["property_offset"](page, key, value) != pos-96-begin:
            continue
        require(mem[begin:begin+page_size] == page, "Unstable property page")
        require(unique is None or page == unique, "Conflicting property pages")
        unique = page
    require(unique is not None, "Missing verified tree for " + key.decode())


def verify(mem, profile):
    for key, value in SETTINGS[profile].items():
        confirm(mem, key.encode(), value.encode())
    for name in (b"surfaceflinger", b"vendor.hwcomposer-3"):
        confirm(mem, b"init.svc." + name, b"running")
    print("PASS retained graphics service states and", len(SETTINGS[profile]),
          "explicit VM settings for", profile)
    print("LIMIT property records do not establish per-frame scheduling decisions")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    instrument_cmd = commands.add_parser("instrument")
    for key in ("guest", "module", "output"):
        instrument_cmd.add_argument(key, type=Path)
    for method, inputs in (("build", ("vendor", "guest", "output")), ("check", ("ram",))):
        sub = commands.add_parser(method)
        sub.add_argument("profile", choices=SETTINGS)
        for key in inputs:
            sub.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.mode == "instrument":
        instrument(args.guest, args.module, args.output)
    elif args.mode == "build":
        build(args.vendor, args.guest, args.profile, args.output)
    else:
        path = args.ram.absolute()
        require(path.name == "ram" and path.resolve(strict=True) == path
                and path.parent.parent == Path("/dev/shm")
                and re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", path.parent.name),
                "Expected private VM RAM")
        nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
        with nav["guest_memory"](path.parent) as mem:
            verify(mem, args.profile)
