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
DOCK_SYSTEM = "79c61830ab6c9886c16eb14ffc728a9cd2b6a95ef1bd7e916780afee2949a2ee"
DOCK_GUEST = "ef022ee41bcadd4bc847f0d5ace779a7fa3006a3ad22733660b410aaef553891"
# Each map trial uses the shift vendor/guest pair, varying just gralloc.
# Pin the library, resulting ext4 partition and rebound guest in that order.
MAPS = {
    "trace": ("3a4b268308217af444c1ff10f270ad923b05ed99ac94c6531e55d1991f206c4b",
              "f0fee032f9fbaea6c200cdcdd84090b03f1acfd3f68c13a397335f39ead5e378",
              "da3c38e4f081868aa7b4684c02a7546c6a76948f301fca3b7f08514ef9bf1ba3"),
    "hold": ("61b282984a438333472fdfb02d93966911718301c60f4e486b619c8788152102",
             "52d6a696257d371f48ef8dd6793c0f935e325bb56a230eb650ad19b13df98c4e",
             "6a3fcc9963a71bdd8817cbb9f02e950087e2ca45a8ad820abe0cb7cc3ddb76f7"),
}
TASKBAR = {
    "scanlines": ("3c201abc7009f63d7705b746ff0a5fe2b3f58773c51d097205619443eeab8129",
                  "b134756ab1df4a01906c56b24c74058b774e65750b07aeb038ab6466d3ed1d24",
                  "2ae33b42b73bf1338fdb3e0ed2336d8567fdd30d3777245c7e176390a6b98db8"),
    "revalidate": ("4a41211024d820647985171d1207c889027570268017aa205a201e952f0ab6be",
                   "ccf0c55dbcd3ad772e9a00b31b9e3a7d05c7b57ba8dc35496b0f53c005255a40",
                   "85fcbfaec3206a88e31d5130d1d67c786b25f1420b716a3c1a54523fa43473b1"),
    "panel": ("f2a76f4ebe66beeffb6b35d8028383c49533c8307aa38d85f85bd39dbad9fcfb",
              "965a7e52902ab747b16311462779aab02ca4030461eabe83c9d4485da99603b0",
              "665eeeace5f9dbd9a2b5a756b003f0e057c30407849a96599a5298e1677fe3df"),
    "keyboard": ("ea40a4478583363fcf92c93d90ebc78926c8f94b1f74611d049cfe222e2767dc",
                 "4c7e3e6490cb66b533b50bcf3017aeba4e390a4c953dc2081832455e75b57542",
                 "e6eef51e8acdf2a1b64b5921dbdc3512ea518ce600bc2ee0538ad89dde2f9fda"),
    "transitions": ("88ba12789e264a44f1780a4ae3656fea65b7130075a469a2d1697c20f50c06a3",
                    "989127aa63c2578b19be86188f738562251940df858e05343826a0e29ded9233",
                    "47b63a5bde93f96a5219827092b0a1047c7dcf460d72e031ca13446ccdde217d"),
    "bars": ("4cf7f68d99bf9cc3600b915d0201512b81b510b49960c51c945fd61784a7f148",
             "b27920667da5344965568345202d6c7c777d79f3962008da18b01ea9f41fc37e",
             "16e9338e596e4528dcb37644045e29c05b5fb78b90198aced5c139cf8fc38789"),
    "home": ("4f0b70a414ea68cee8721f525bc7e480998bef8d8d782f795aef799b82530157",
             "458602ea3b45de5fb480661a75d81d39eca98e51fa76ec6010c1df63a574fecd",
             "36d7da78b29a876bc21ef6bb940ebe4ba37bb6db4b0ab714ce551d6cc4c4ff00"),
}
RENDERERS = {
    "color": "c4f54e61f9872e75077c55c58b8604dff581ddf1b55aec8e2032f15888f850fe",
    "gputime": "2124f3875043654de46dbf7c9092aa4837ec724a720d510f927409346acea79d",
    "lanes": "ddd712a709777cc4d22088aba5cbdeae86f2d1af4d93fa34e72dd1ff100781f0",
}
COMPOSERS = {
    "trace": (302672, "100f0d031a063c80287a5f99133589b6695823fed476568ecd953a3d57b9e1c2"),
    "layers": (302672, "e4098b73a75ab020d40bddf99f54e6a590b67a356653b2b883da9fc151a9a032"),
    "direct": (302800, "653294b22818084e18a0913ef6bcde499e53d1c0876ec460c5ed8c16ca550f95"),
    "cached": (302856, "557adfb99c7cfe478db31f0b7025ed2fb233d7c34822a70194d5ade86e7788f5"),
}
# On a 60 Hz display the offset API imposes a minimum app work time
# of 16.67 ms. Use the separate duration API for shorter app intervals.
WORK_TIMES = {"debug.sf.use_phase_offsets_as_durations": "true",
              "debug.sf.late.sf.duration": "9666667",
              "debug.sf.late.app.duration": "12500000"}
OFFSETS = {
    "work": WORK_TIMES,
    # Reserve three more milliseconds before the targeted flip. Keep
    # the same app budget for a direct comparison against 705.
    "earlier": {**WORK_TIMES, "debug.sf.late.sf.duration": "12666667"},
    "headroom": {"ro.surface_flinger.vsync_sf_event_phase_offset_ns": "4000000",
                 "ro.surface_flinger.vsync_event_phase_offset_ns": "4000000"},
    "sync": {"ro.surface_flinger.vsync_sf_event_phase_offset_ns": "7000000",
             "ro.surface_flinger.vsync_event_phase_offset_ns": "7000000"},
    "budget": {"ro.surface_flinger.vsync_sf_event_phase_offset_ns": "7000000",
               "ro.surface_flinger.vsync_event_phase_offset_ns": "4000000"},
    "shift": {"ro.surface_flinger.vsync_sf_event_phase_offset_ns": "4000000"},
    "lead": {"ro.surface_flinger.vsync_event_phase_offset_ns": "-2000000"},
}
# The original image builder predates the restore-only timing profiles.
COMPOSERS.update({key: COMPOSERS["cached"] for key in ("shift", "lead")})
SETTINGS = {
    "control": {},
    **{key: {} for key in COMPOSERS},
    **{key: {} for key in RENDERERS},
    "duration": {"debug.sf.use_phase_offsets_as_durations": "true", "debug.sf.late.sf.duration": "30000000"},
    "pace": {"debug.sf.enable_gl_backpressure": "false"},
    "phase": {"ro.surface_flinger.vsync_sf_event_phase_offset_ns": "8000000"},
    **{key: OFFSETS[key] for key in ("shift", "lead")},
}
# SHA-256 of the standalone vendor image and matching timed guest ramdisk.
PINS = {
    "control": (tools["VENDOR"], TIMED),
    "trace": ("7f367d09f0889ff6764c952f7a2d1f21178e2cfc84478154b124f0bea28a4e42",
              "3214a9f9888c51707728a2bbd58ac8d5f340c5a6bbb00404b54db4902cf27834"),
    "layers": ("7cc1c7954791e5be91b441ca16ef5efc84bfe57d684d41e6c4b194f370c60dd6",
               "0c8f43f42e6226109e7fe4e4c216d0dfb9e3d82f163671d59fef79d8a9a12039"),
    "direct": ("b7d8a1269a618271778175f0d00216d351f3456de94dd27e3aa1622f7dfcce07",
               "ae5ee6c3b5a02609a67295c8ee1ea81c35024f2bda2e3a36824e9f12b8ad1f7f"),
    "cached": ("7536c663520b7108f0f53b289548e612ab111a7784dbc27e406e183104988b97",
               "04a93026396034cd133dc9af9870ce8e522f5f37cc3d43d82829e47c597608ce"),
    "shift": ("5f55b03eefd3d107f1c3cf48b73d4d329bdb8ecbf5788d093d7dc2b990fdd7ab",
              "87555d06066d164fe32cd329af0773296f1619a287caa388ccb7f24c3084bcaf"),
    "lead": ("251eeb4007115275f6e7bdec882935f301f2771425b7a37540d0ef71c1501dd6",
             "5389fa474b723bba70ec57c7ad8ed002c8728a48b6d2def1a9fee112e44666d9"),
    "color": ("0f285496b94aba32fabad8d988b978574b1f0f9cbc2db917a728d47da2b446c7",
              "ca5a7404602fe248cda2b50fc5789be9b1d7dd0ad93f8ebda7165e7cdc90626d"),
    "gputime": ("652d84b0eb75b045359a07161f68f8e202272dc26ea69b4bb57bec2c5038a50f",
                "20c6a307d13dbccb9a6f0df72eab8e9b4c8d7217d8f4fe60bb28fcde432eeeb6"),
    "lanes": ("e0b66e9eb1d074d32d4d2cdebbc61238146042c318bfb269de593fa52fe8b782",
              "1c2b65733862ef97ab7d8ee7466796c58845fb6c38d18a700bd1a9c656c9ab17"),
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


def manifest(vendor, system=SYSTEM):
    return f"{system}  system.img\n{vendor}  vendor.img\n".encode()


def properties(data, profile):
    require(digest(data) == tools["PROP"], "Unexpected VM vendor properties")
    extra = b"".join(f"{key}={value}\n".encode() for key, value in SETTINGS[profile].items())
    require(all(key.encode() not in data for key in SETTINGS[profile]), "Duplicate scheduling setting")
    return data + extra


def ramdisk(blob, profile):
    require(digest(blob) == TIMED, "Expected the timed trial 622 ramdisk")
    return rebind(blob, tools["VENDOR"], *PINS[profile])


def rebind(blob, original, new, expected, system=SYSTEM):
    stream = zlib.decompressobj(31)
    stream.decompress(blob)
    require(stream.eof and stream.unused_data, "Missing guest ramdisk overlay")
    raw = gzip.decompress(stream.unused_data)
    old = original.encode()
    require(raw.count(old) == 1 and raw.count(system.encode()) == 1, "Wrong image bindings")
    result = blob
    if original != new:
        result = blob[:-len(stream.unused_data)] + gzip.compress(raw.replace(old, new.encode()), 6, mtime=0)
    require(digest(result) == expected, "Unexpected updated ramdisk")
    return result


def build_map(profile, vendor, guest, library, output):
    replace_driver(vendor, guest, library, output, PINS["shift"], MAPS[profile], 104960,
                   "/lib64/libminigbm_gralloc.so", "same_process_hal_file", "0644",
                   "39004be8a1b4ae322118236a7a8a516f3048aea8956a9f106e7f1f807261c9a6")
    print("PASS VM mapper", profile, "vendor", MAPS[profile][1])


FORMAT_SERVICE = (
    "08c0c1e9f33018327b3757307eab69faff583d5cbac37f5c553a1cffb556e0a5",
    "b31e3845bafbc837d1455b133e9b47f3a8292c799165b155c7700f0189a30b4e",
    "e202bf8d1d3ebe163aecdb98e658fe189c079a29eb18af43951394873d6b4121",
)


def build_formats(vendor, guest, allocator, output):
    """Separate unsupported capability probes from actual allocation requests."""
    replace_driver(vendor, guest, allocator, output, TASKBAR["revalidate"][1:], FORMAT_SERVICE,
                   36168, "/bin/hw/android.hardware.graphics.allocator-service.minigbm",
                   "hal_graphics_allocator_default_exec", "0755",
                   "61469b590e25199d26125632cdb1152dcbadd759512062ca5299b5943e28cd3e", DOCK_SYSTEM)
    print("PASS VM format service vendor", FORMAT_SERVICE[1])


def build_taskbar(profile, vendor, guest, composer, output):
    sizes = {"bars": 302856, "home": 319240, "transitions": 319240, "keyboard": 319240,
             "panel": 319240, "revalidate": 319240, "scanlines": 319240}
    source, prior, system = MAPS["hold"][1:], COMPOSERS["cached"][1], SYSTEM
    if profile in ("keyboard", "panel", "revalidate", "scanlines"):
        # The dock launcher was built on top of the transitions vendor.
        prior, source_vendor, _ = TASKBAR["transitions"]
        source, system = (source_vendor, DOCK_GUEST), DOCK_SYSTEM
    replace_driver(vendor, guest, composer, output, source, TASKBAR[profile], sizes[profile],
                   "/bin/hw/android.hardware.composer.hwc3-service.drm",
                   "hal_graphics_composer_default_exec", "0755", prior, system)
    print("PASS VM taskbar", profile, "vendor", TASKBAR[profile][1])


def replace_driver(vendor, guest, driver, output, source, pins, length, path, label, mode, prior,
                   system=SYSTEM):
    require(not os.path.lexists(output), "Use a new VM output directory")
    lib_pin, image_pin, guest_pin = pins
    original, source_pin = source
    require(guest.is_file() and not guest.is_symlink() and guest.stat().st_size <= 32 << 20,
            "Expected a regular private VM guest image")
    blob = guest.read_bytes()
    require(digest(blob) == source_pin, "Wrong input ramdisk for driver update")
    init = rebind(blob, original, image_pin, guest_pin, system)
    binary = tools["verified"](driver, length, lib_pin)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        stage = Path(tmp) / "guest"
        stage.mkdir(mode=0o700)
        image = stage / "vendor.img"
        image.write_bytes(tools["verified"](vendor, 192 << 20, original))
        edit = runpy.run_path(str(HERE / "responsive-images.py"))
        edit["update"](image, path, label, prior, lambda _: binary, mode=mode)
        subprocess.run(["e2fsck", "-fn", image], check=True, capture_output=True)
        require(edit["digest"](image) == image_pin, "Unexpected VM vendor readback")
        (stage / "images.sha256").write_bytes(manifest(image_pin, system))
        (stage / "guest.gz").write_bytes(init)
        stage.rename(output)


def build(vendor, guest, profile, output, composer=None, renderer=None):
    require((composer is not None) == (profile in COMPOSERS or profile in RENDERERS),
            "Expected --composer only for driver profiles")
    require((renderer is not None) == (profile in RENDERERS),
            "Expected --renderer for color, gputime or lanes")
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
        if composer is not None:
            driver = tools["verified"](composer, *COMPOSERS.get(profile, COMPOSERS["trace"]))
            edit = runpy.run_path(str(HERE / "responsive-images.py"))
            edit["update"](image, "/bin/hw/android.hardware.composer.hwc3-service.drm",
                           "hal_graphics_composer_default_exec",
                           "fddd5330d3deec37c995763a817a72cf88ef152635600c4a88273549e40884a8",
                           lambda _: driver, mode="0755")
            if renderer is not None:
                swift = tools["verified"](renderer, 27109216, RENDERERS[profile])
                edit["update"](image, "/lib64/hw/vulkan.pastel.so", "same_process_hal_file",
                               "6a29cffd058ebfdf16245a0d73d66eba12cafe0652b70f64ed70d88420e4f580",
                               lambda _: swift)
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


def confirm_properties(mem, profile):
    settings = OFFSETS[profile] if profile in OFFSETS else SETTINGS[profile]
    for key, value in settings.items():
        confirm(mem, key.encode(), value.encode())
    for name in (b"surfaceflinger", b"vendor.hwcomposer-3"):
        confirm(mem, b"init.svc." + name, b"running")


def verify(mem, profile):
    require(profile not in COMPOSERS and profile not in RENDERERS,
            "Use audit-h4-composer.py with the captured frames for driver profiles")
    confirm_properties(mem, profile)
    print("PASS retained graphics service states and", len(SETTINGS[profile]),
          "explicit VM settings for", profile)
    print("LIMIT property records do not establish per-frame scheduling decisions")


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    instrument_cmd = commands.add_parser("instrument")
    mapper = commands.add_parser("map")
    formats = commands.add_parser("formats")
    for key in ("vendor", "guest", "allocator", "output"):
        formats.add_argument(key, type=Path)
    bar = commands.add_parser("taskbar")
    bar.add_argument("profile", choices=TASKBAR)
    for key in ("vendor", "guest", "composer", "output"):
        bar.add_argument(key, type=Path)
    mapper.add_argument("profile", choices=MAPS)
    for key in ("vendor", "guest", "library", "output"):
        mapper.add_argument(key, type=Path)
    for key in ("guest", "module", "output"):
        instrument_cmd.add_argument(key, type=Path)
    for method, inputs in (("build", ("vendor", "guest", "output")), ("check", ("ram",))):
        sub = commands.add_parser(method)
        sub.add_argument("profile", choices=SETTINGS)
        if method == "build":
            sub.add_argument("--composer", type=Path)
            sub.add_argument("--renderer", type=Path)
        for key in inputs:
            sub.add_argument(key, type=Path)
    args = parser.parse_args()
    if args.mode == "instrument":
        instrument(args.guest, args.module, args.output)
    elif args.mode == "map":
        build_map(args.profile, args.vendor, args.guest, args.library, args.output)
    elif args.mode == "formats":
        build_formats(args.vendor, args.guest, args.allocator, args.output)
    elif args.mode == "taskbar":
        build_taskbar(args.profile, args.vendor, args.guest, args.composer, args.output)
    elif args.mode == "build":
        build(args.vendor, args.guest, args.profile, args.output, args.composer, args.renderer)
    else:
        path = args.ram.absolute()
        require(path.name == "ram" and path.resolve(strict=True) == path
                and path.parent.parent == Path("/dev/shm")
                and re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", path.parent.name),
                "Expected private VM RAM")
        nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
        with nav["guest_memory"](path.parent) as mem:
            verify(mem, args.profile)
