"""Exercise only a disposable, unlocked H4 KVM guest. Keep frame samples private."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import sys
import time

here = Path(__file__).parent
vk = runpy.run_path(str(here / "read-vkms-preview.py"))
measure = runpy.run_path(str(here / "measure-vm-tap.py"))["run"]
command = runpy.run_path(str(here / "capture-vm-frame.py"))["command"]
DRAWER = "d32fd465c78d516a573a6b672cbca90ee156a0454cbc8dea91f88199cba6a59c"


def drawer(fmt, rgb):
    # Both rows of icons and labels were identical in two reviewed portrait boots.
    if fmt != "AR24" or len(rgb) != 384*512*3:
        return False
    region = b"".join(rgb[(384*y+50)*3:(384*y+330)*3] for y in range(73, 194))
    expected = ("117dc71053e6b5fc2735e077ab524339745fdd6c66c06be5870b9c2128ddd39d"
                if os.environ.get("J72T_VM_TABLET_STYLE") else DRAWER)
    return hashlib.sha256(region).hexdigest() == expected and not vk["striped_frame"](rgb)


def settings_sample(data):
    # Green channel, one pixel in four, rows 32 through 459. Compare
    # the upper Settings list below search and above the taskbar tutorial.
    region = data[(62-32)*96:(245-32)*96]
    return hashlib.sha256(region).hexdigest() == "e3a723eb7d043e9b152fcf2a776d80db7668a801c74b281d029de1a6faf6931c"


def drawer_sample(data):
    # The same icon rows checked by drawer(), on the timing grid.
    region = b"".join(data[y*96+13:y*96+82] for y in range(41, 162))
    if os.environ.get("J72T_VM_TABLET_STYLE"):
        return hashlib.sha256(region).hexdigest() == "47235ae9c08898c483f50d91dad8c1f11070d7bd47c0651e8430c2e607b90529"
    return hashlib.sha256(region).hexdigest() == "c8d294154ea67d7bd7a84293629e17e059a9355986e222b9ecd0e6bfd28fdaa4"


def dock_sample(data):
    # Time the settled dock icons, excluding the navigation keys.
    region = b"".join(data[y*96+20:y*96+62] for y in range(413, 428))
    if os.environ.get("J72T_VM_TABLET_STYLE"):
        return hashlib.sha256(region).hexdigest() == "7aedd60a72bb207e23bedaff7502a5c2b4d69253fbc9f2c1baeef955a914bbdd"
    return hashlib.sha256(region).hexdigest() == "ab2d0dfad43286c6f09e251ff6f7bbb50d1d9e4cf630bfd5f09f50bd7ace4a44"


def settings(fmt, rgb):
    if fmt != "AR24" or len(rgb) != 384*512*3 or vk["striped_frame"](rgb):
        return False
    region = b"".join(rgb[(384*y+10)*3:(384*y+190)*3] for y in range(62, 245))
    return hashlib.sha256(region).hexdigest() == "5bfe2077b2a3076db03df620e7507868dbade58bbdfd816af3af52b1da045d9e"


def settings_uncovered(fmt, rgb):
    # On the first launch Launcher3 may show its taskbar tutorial. After
    # returning Home and reopening Settings the Display row must be exposed.
    if not settings(fmt, rgb):
        return False
    rows = b"".join(rgb[(384*y+10)*3:(384*y+300)*3] for y in range(268, 378))
    return hashlib.sha256(rows).hexdigest() == "c9be64f80c8fa4241026c223b66919b42a1d2a75153726dc806fd05788dc1a3c"


def files_sample(data):
    # Empty Downloads folder after opening Files on a fresh VM.
    return hashlib.sha256(data[:266*96]).hexdigest() == "54790065b46b8933af1ea7ad46ba9fb86d2d68c631cbe36d57e834136a7ab4fa"


def downloads(fmt, rgb):
    return (fmt == "AR24" and len(rgb) == 384*512*3 and not vk["striped_frame"](rgb)
            and hashlib.sha256(rgb[32*1152:298*1152]).hexdigest() ==
            "15a1d2db4cf581611beda6c08a467e00f32d73d9c7fcd14f5bd49bea0142c782")


def check(work, output, origin=None):
    def expect(name, match, previous=0):
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            seq, _, fmt, _, rgb = vk["snapshot"](work)
            if seq > previous and match(fmt, rgb):
                with (output / (name + ".png")).open("xb") as out:
                    out.write(vk["png"](rgb))
                return seq
            time.sleep(.08)
        if seq > previous:
            with (output / (name + "-failed.png")).open("xb") as out:
                out.write(vk["png"](rgb))
            if vk["striped_frame"](rgb):
                print("VM runtime failure: repeated horizontal stripes on " + name, flush=True)
        raise RuntimeError("No new matching frame for " + name)

    seq = expect("home", vk["launcher_sample"])
    # Give the launcher time to attach touch listeners after its first frame.
    time.sleep(.5)
    stats = {}
    actions = [
        ("drawer", (184, 392, 150, 3, 115), drawer),
        ("return", (302, 498, 65, 3, None), vk["launcher_sample"]),
    ]
    if os.environ.get("J72T_VM_NAV_TEST") == "1":
        for index, x in enumerate((302, 268, 302, 268), 2):
            key = "return" if x == 302 else "back"
            actions.append((f"drawer{index}", actions[0][1], drawer))
            actions.append((f"{key}{index}", (x, 498, 65, 3, None), vk["launcher_sample"]))
    if os.environ.get("J72T_VM_SWIPE_TEST") == "1":
        for index in range(1, 4):
            actions.append((f"open{index}", actions[0][1], drawer))
            actions.append((f"close{index}", (184, 213, 150, 3, 445), vk["launcher_sample"]))
    if os.environ.get("J72T_VM_SETTINGS_TEST") == "1":
        for suffix in ("", "2"):
            actions.extend([("apps" + suffix, actions[0][1], drawer),
                            ("settings" + suffix, (118, 168, 65, 9, None), settings),
                            ("leave" + suffix, (302, 498, 65, 4, None), vk["launcher_sample"])])
    if os.environ.get("J72T_VM_FILES_TEST") == "1":
        for suffix in ("", "2"):
            actions.extend([("filemenu" + suffix, actions[0][1], drawer),
                            ("files" + suffix, (266, 89, 65, 8, None), downloads),
                            ("fileexit" + suffix, (302, 498, 65, 4, None), vk["launcher_sample"])])
    samples = {settings: settings_sample, drawer: drawer_sample, vk["launcher_sample"]: dock_sample,
               downloads: files_sample}
    for name, action, match in actions:
        result = measure(work, *action, match=samples[match], origin=origin)
        final = settings_uncovered if name == "settings2" and os.environ.get("J72T_VM_FILES_TEST") == "1" else match
        seq = expect(name, final, seq)
        stats[name] = result
        channel = "VM swipe" if name.startswith(("open", "close")) else "VM touch"
        if name.startswith(("apps", "settings", "leave")):
            channel = "VM app"
        if name.startswith("file"):
            channel = "VM Files"
        print(channel, name, json.dumps(result, sort_keys=True), flush=True)
    with (output / "input.json").open("x") as out:
        json.dump(stats, out, indent=2)
    print("VM H4 app drawer and Home verified", flush=True)


def run(work, destination, origin=None):
    work = work.resolve(strict=True)
    endpoint = work / "state.sock"
    if (work.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not all((work / flag).is_file() for flag in
                       ("adbe-preview", "touch-enabled", "input-enabled", "preview-enabled", "h4-selftest"))
            or endpoint.is_symlink() or not endpoint.is_socket() or endpoint.stat().st_uid != os.getuid()):
        raise ValueError("Expected a private H4 test VM with a dedicated QMP endpoint")
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(str(endpoint))
        with sock.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise RuntimeError("Bad greeting")
            command(stream, "qmp_capabilities")
            if not command(stream, "query-status")["running"]:
                raise RuntimeError("VM already stopped")
            try:
                destination.mkdir(mode=0o700)
                check(work, destination, origin)
            finally:
                # Allow the harness to scan retained logd data before guest RAM is released.
                command(stream, "quit")


if __name__ == "__main__":
    os.umask(0o077)
    run(Path.cwd(), Path(sys.argv[1]))
