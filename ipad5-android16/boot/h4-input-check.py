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


def waiting_for_status(name, rgb):
    # Exact first-Home wallpaper before either the clock or battery is drawn.
    # This frame cannot satisfy the power test or trigger a touch.
    return (name == "home" and len(rgb) == 384 * 512 * 3 and
            hashlib.sha256(rgb[:14 * 1152]).hexdigest() ==
            "d77814960c7458025282e0a274783a527d615791873b3c0a4bb24ef4d596b111")


def check_power_icon(name, rgb):
    # Home frames from the fixed H4 Canvas wallpaper. Keep samples clear of edges
    # where the 46, 76 and 106 second source transitions could race navigation.
    if name in ("home", "homeFiles"):
        expected = "308d305fbf46132a56ed9398d40b20886dc6d8353fbfa584e6bc7e4be9c31874"
    elif name in ("leave2", "fileexit"):
        expected = "d51d7ce61d26bf289a1e30e4782f02c4c0227e07028e9e714782b10dcbb352cf"
    else:
        return
    icon = b"".join(rgb[(384*y+365)*3:(384*y+371)*3] for y in range(2, 11))
    if len(rgb) != 384*512*3 or hashlib.sha256(icon).hexdigest() != expected:
        raise ValueError("Unexpected VM battery icon on " + name)
    if name == "homeFiles":
        print("VM battery icons verified offline charging unplugged", flush=True)


def drawer(fmt, rgb):
    # Both rows of icons and labels were identical in two reviewed portrait boots.
    if fmt != "AR24" or len(rgb) != 384*512*3:
        return False
    region = b"".join(rgb[(384*y+50)*3:(384*y+330)*3] for y in range(73, 194))
    expected = (vk["tablet_digest"](
            "117dc71053e6b5fc2735e077ab524339745fdd6c66c06be5870b9c2128ddd39d",
            "86c15a4cb4fcef9c1186463c93c8599ffae2be8b1c98fe6123863b21daa96519")
                if os.environ.get("J72T_VM_TABLET_STYLE") else DRAWER)
    return hashlib.sha256(region).hexdigest() == expected and not vk["striped_frame"](rgb)


def app_digest(default, canvas):
    return canvas if os.getenv("J72T_VM_APP_CANVAS") else default


def settings_sample(data):
    # Green channel, one pixel in four, rows 32 through 459. Compare
    # the upper Settings list below search and above the taskbar tutorial.
    region = data[(62-32)*96:(245-32)*96]
    return hashlib.sha256(region).hexdigest() == app_digest(
        "e3a723eb7d043e9b152fcf2a776d80db7668a801c74b281d029de1a6faf6931c",
        "a63cf37f8aaac9b3e97eb49b4e68d08f3887f4aa982a056bd6bee55a7b15f8c4")


def drawer_sample(data):
    # The same icon rows checked by drawer(), on the timing grid.
    region = b"".join(data[y*96+13:y*96+82] for y in range(41, 162))
    if os.environ.get("J72T_VM_TABLET_STYLE"):
        return hashlib.sha256(region).hexdigest() == vk["tablet_digest"](
            "47235ae9c08898c483f50d91dad8c1f11070d7bd47c0651e8430c2e607b90529",
            "6d712a1336ec2c8311d2fba2a3508feff2bc7077945307800a3a432b3bc226c7")
    return hashlib.sha256(region).hexdigest() == "c8d294154ea67d7bd7a84293629e17e059a9355986e222b9ecd0e6bfd28fdaa4"


def dock_sample(data):
    # Time the settled dock icons, excluding the navigation keys.
    region = b"".join(data[y*96+20:y*96+62] for y in range(413, 428))
    if os.environ.get("J72T_VM_TABLET_STYLE"):
        return hashlib.sha256(region).hexdigest() == vk["tablet_digest"](
            "7aedd60a72bb207e23bedaff7502a5c2b4d69253fbc9f2c1baeef955a914bbdd",
            "3b0639f1d68f2c899a531cf4625bebcf85fa112b4b1ed986aab5baf4872bf114")
    return hashlib.sha256(region).hexdigest() == "ab2d0dfad43286c6f09e251ff6f7bbb50d1d9e4cf630bfd5f09f50bd7ace4a44"


def reduced_home_sample(data):
    # Require the complete app row on the timing grid too. The Gallery
    # icon has two reviewed rasterizations after returning from apps.
    # Use exact pins, never a color-distance or changed-pixel threshold.
    if len(data) != 428 * 96:
        return False
    field = b"".join(data[y*96+45:y*96+84] for y in range(3, 21))
    if hashlib.sha256(field).hexdigest() != "6e93edc1f6878e49fd0a5503516fb878756c114333491f8439957416d53da6a4":
        return False
    row = b"".join(data[y*96+22:y*96+74] for y in range(345, 387))
    dock = b"".join(data[y*96+20:y*96+62] for y in range(413, 428))
    if os.getenv("J72T_VM_HOME_COMPOSER") == "1":
        # The two settled dock rasterizations were both captured in separate
        # 629 tours with the independently checked full Home app row.
        return (hashlib.sha256(row).hexdigest() ==
                "39ae0dda7f87b32b3c867756d6d193b8da141f2968c6798ae2c006783834f67f"
                and hashlib.sha256(dock).hexdigest() in {
                    "70ec7a0c2b530100f47199b13643199f1810b8a3bbd952740c16bb16157f57ad",
                    "e70f9e85549d2e3f5df197d8ecf8fc58790800d299894a0d1112258dbc68741f",
                })
    if hashlib.sha256(row).hexdigest() != "829550fd84b29bb6753fa33461851851f361cdeb3646d5eb1de21178a55205a6":
        return False
    return hashlib.sha256(dock).hexdigest() in {
        "3b0639f1d68f2c899a531cf4625bebcf85fa112b4b1ed986aab5baf4872bf114",
        "589de31cbb5830e189f4992d0f7b707fa074bda9448aa9892fbce2697f263620",
    }


def settings(fmt, rgb):
    if fmt != "AR24" or len(rgb) != 384*512*3 or vk["striped_frame"](rgb):
        return False
    region = b"".join(rgb[(384*y+10)*3:(384*y+190)*3] for y in range(62, 245))
    return hashlib.sha256(region).hexdigest() == app_digest(
        "5bfe2077b2a3076db03df620e7507868dbade58bbdfd816af3af52b1da045d9e",
        "a3ac31ae17833c8df6110d2a9a78b3b3fd287a63a4714b63ae646e4ee0bc4e8b")


def settings_uncovered(fmt, rgb):
    # On the first launch Launcher3 may show its taskbar tutorial. After
    # returning Home and reopening Settings the Display row must be exposed.
    if not settings(fmt, rgb):
        return False
    rows = b"".join(rgb[(384*y+10)*3:(384*y+300)*3] for y in range(268, 378))
    return hashlib.sha256(rows).hexdigest() == app_digest(
        "c9be64f80c8fa4241026c223b66919b42a1d2a75153726dc806fd05788dc1a3c",
        "8b274d2d486bed02827d28fe459c7c870de1970194ce951c42dbe831270e0bac")


def files_sample(data):
    # Empty Downloads folder after opening Files on a fresh VM.
    return hashlib.sha256(data[:266*96]).hexdigest() == app_digest(
        "54790065b46b8933af1ea7ad46ba9fb86d2d68c631cbe36d57e834136a7ab4fa",
        "524dbd336dec31c030c17e86c8fb466d76f1e60e069c416aad6028b97f6d37ef")


def downloads(fmt, rgb):
    return (fmt == "AR24" and len(rgb) == 384*512*3 and not vk["striped_frame"](rgb)
            and hashlib.sha256(rgb[32*1152:298*1152]).hexdigest() ==
            app_digest(
                "15a1d2db4cf581611beda6c08a467e00f32d73d9c7fcd14f5bd49bea0142c782",
                "9e8512ee1ca47bca63538e531259b6bd4108c037cc2f977cd6b4bec76347eeb6"))


def toolbar_checks(full_pin, grid_pin):
    # Clock time and date are live. Check only the fixed app controls
    # above the digits. Search has a distinct bar and microphone icon.
    def full(fmt, rgb):
        return (fmt == "AR24" and len(rgb) == 384*512*3 and not vk["striped_frame"](rgb)
                and hashlib.sha256(rgb[13*1152:52*1152]).hexdigest() == full_pin)

    def sample(data):
        return len(data) == 428*96 and hashlib.sha256(data[:20*96]).hexdigest() == grid_pin

    return full, sample


_clock, _clock_sample = toolbar_checks(
    "5cd6f0a3e575e8da00fa9416b1e12277cce4a12360f106b04790c0cfc7df497d",
    "681e1bcffa7dc715fd262e2dbb3cb610de7e1a090cda217ba501b3a90fedb959")
_canvas_clock, _canvas_clock_sample = toolbar_checks(
    "02d4ae86d11fa8d6fff78982ba2cbf901e617b948f49a2df61c4029b8adba690",
    "3fb82f6d0ab89c76025d0733c5cf30729b01ce96e969690f3a5dda342b2d5ffa")


def clock(fmt, rgb):
    verify = _canvas_clock if os.getenv("J72T_VM_CLOCK_CANVAS") else _clock
    return verify(fmt, rgb)


def clock_sample(data):
    verify = _canvas_clock_sample if os.getenv("J72T_VM_CLOCK_CANVAS") else _clock_sample
    return verify(data)


search, search_sample = toolbar_checks(
    "4e1c69720168ae65412eafcd6204d3820412c1d796ee6b05e2aa2ae764c23ad6",
    "a6603d5652d3e61053aa09ba30eb43bab7294bf17f65875844b07de7408e0e0a")


def spread_header(fmt, rgb):
    # The test widget only applies its 1.25x zoom after two tracked fingers,
    # ScaleGestureDetector callbacks and the final release. Check the larger
    # search field on both axes and the unchanged app row below it.
    if fmt != "AR24" or len(rgb) != 384*512*3 or vk["striped_frame"](rgb):
        return False
    def bright(x, y):
        i = (384*y+x)*3
        return min(rgb[i:i+3]) > 210
    icons = b"".join(rgb[(384*y+89)*3:(384*y+296)*3] for y in range(377, 419))
    return (hashlib.sha256(icons).hexdigest() ==
            vk["canvas_app_row"]()
            and sum(bright(x, 44) for x in range(128, 154)) >= 15
            and sum(bright(260, y) for y in range(16, 74)) in range(31, 35)
            and sum(bright(x, y) for x in range(32, 110) for y in range(24, 64)) > 100
            and not bright(360, 44)
            and not bright(260, 20) and not bright(260, 70))


def pinch_input(stream, expand):
    if not any(m["current"] and m["absolute"] and m["name"] == "QEMU HID Tablet"
               for m in command(stream, "query-mice")):
        raise RuntimeError("Missing QEMU tablet")
    def send(*events):
        command(stream, "input-send-event", events=list(events))
    def axis(name, value, maximum):
        return dict(type="abs", data=dict(axis=name, value=round(value * 32767 / maximum)))
    def button(name, pressed):
        return dict(type="btn", data=dict(button=name, down=pressed))
    # Tablet Android ends scale callbacks below 32 mm (about 101 sample
    # pixels here). Finish the pinch above that floor, at 116 / 218.
    start, end = (237, 178) if expand else (149, 200)
    try:
        send(axis("x", start, 383), axis("y", 44, 511), button("left", True))
        time.sleep(.12)
        send(button("right", True))
        time.sleep(.22)
        for step in range(1, 13):
            send(axis("x", start + step * (end - start) / 12, 383))
            time.sleep(.075)
    finally:
        try:
            send(button("right", False))
            time.sleep(.12)
        finally:
            send(button("left", False))


def after_light(uptime, restore_ms):
    # VKMS records boottime in ns. DWI truncates boottime to whole ms.
    # A frame within the same millisecond has ambiguous ordering.
    return restore_ms is None or uptime >= (restore_ms + 1) / 1000


def settled_buttons(rgb):
    # The initial and post-navigation tablet308 frames in trials 310-315
    # share all 675 threshold bits. Check shape as well as pixel count.
    if len(rgb) != 384 * 512 * 3:
        return False
    bits = bytes(min(rgb[k:k+3]) > 224 for x in (260, 295, 329)
                 for y in range(452, 467)
                 for k in range((384*y+x)*3, (384*y+x+15)*3, 3))
    return hashlib.sha256(bits).hexdigest() == "aa66b3518935b67da090144859ae0dd0b1d47c436ca0e337ab8bf0129d4a700e"


def drawer_home_row(fmt, rgb):
    """Locate all three navigation glyphs on the fixed portrait Canvas drawer."""
    if not drawer(fmt, rgb):
        raise ValueError("Expected the rendered app drawer before returning Home")
    # Two observed layouts: dark buttons at the bottom or light buttons above
    # an empty navigation strip. A blank bar is not a valid touch target.
    rows = []
    for y, expected in ((498, "bd07077571ba9e5f387e43c0b8aabe562677ed3dc485d9219cbb3ee51710a127"),
                        (459, "9b2a9f7f8bbd5372b289f67206f7bd99d91b67284945d0720fe1717eedeafa3c")):
        bits = bytes((max(rgb[k:k+3]) < 130 if y == 498 else min(rgb[k:k+3]) > 224)
                     for x in (268, 302, 336) for r in range(y-7, y+8)
                     for k in range((384*r+x-7)*3, (384*r+x+8)*3, 3))
        if hashlib.sha256(bits).hexdigest() == expected:
            rows.append(y)
    if len(rows) != 1:
        raise ValueError("Missing or ambiguous drawer navigation buttons")
    return rows[0]


def check(work, output, origin=None, stream=None, ring=None, checkpoint=None, *, focus_delivered=False,
          locate_drawer_home=False):
    def expect(name, match, previous=0, *, restore_ms=None):
        deadline = time.monotonic() + 10
        tablet_wake = restore_ms is not None and os.getenv("J72T_VM_BOUND_TABLET") == "1"
        partial = 0
        first_home = name == "home" and focus_delivered and os.getenv("J72T_VM_BOUND_TABLET") == "1"
        status_waits = rejected = 0
        wait_start = time.monotonic()
        while time.monotonic() < deadline:
            if first_home and previous:
                frame = vk["snapshot"](work, after=previous, deadline=deadline)
            else:
                frame = vk["snapshot"](work)
            seq, _, fmt, uptime, rgb = frame
            if seq > previous and after_light(uptime, restore_ms) and match(fmt, rgb):
                if tablet_wake and not settled_buttons(rgb):
                    partial += 1
                    previous = seq
                    time.sleep(.012)
                    continue
                if os.environ.get("J72T_VM_POWER") and waiting_for_status(name, rgb):
                    previous = seq
                    status_waits += 1
                    if not first_home:
                        time.sleep(.04)
                    continue
                if first_home:
                    print("VM initial Home samples", json.dumps(dict(
                        status_pending=status_waits, launcher_pending=rejected, sequence=seq,
                        elapsed_ms=round((time.monotonic() - wait_start) * 1000, 1))), flush=True)
                with (output / (name + ".png")).open("xb") as out:
                    out.write(vk["png"](rgb))
                if os.environ.get("J72T_VM_POWER"):
                    check_power_icon(name, rgb)
                if restore_ms is not None:
                    if tablet_wake:
                        print("VM wake buttons verified after partial frames", partial, flush=True)
                    print("VM wake frame after restore us", round(uptime * 1e6) - restore_ms * 1000,
                          flush=True)
                return seq
            if first_home:
                previous = seq
                rejected += 1
            else:
                time.sleep(.08)
        if seq > previous:
            with (output / (name + "-failed.png")).open("xb") as out:
                out.write(vk["png"](rgb))
            if vk["striped_frame"](rgb):
                print("VM runtime failure: repeated horizontal stripes on " + name, flush=True)
        raise RuntimeError("No new matching frame for " + name)

    check_start = time.monotonic()
    seq = expect("home", vk["launcher_sample"])
    if origin is not None and focus_delivered:
        print(f"VM home check start ms {(check_start-origin)*1000:.1f} "
              f"duration ms {(time.monotonic()-check_start)*1000:.1f}", flush=True)
    # The tablet run has both an InputDispatcher grant and a fresh Home
    # sample. Keep the legacy settling time on controls without this proof.
    if focus_delivered and os.getenv("J72T_VM_BOUND_TABLET") == "1":
        print("VM first swipe after confirmed focus without fixed delay", flush=True)
    else:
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
               downloads: files_sample, clock: clock_sample, search: search_sample}
    if os.getenv("J72T_VM_NO_ANIM") == "1" and os.getenv("J72T_VM_APP_CANVAS"):
        samples[vk["launcher_sample"]] = reduced_home_sample
        print("VM reduced motion Home field, row and dock required", flush=True)
    quick = os.getenv("J72T_VM_SHORTCUT_TEST") == "1"
    if quick:
        for label, x, y, match in (("Settings", 277, 391, settings), ("Files", 221, 391, downloads),
                                   ("Clock", 57, 44, clock), ("Search", 249, 44, search)):
            actions.append(("tap" + label, (x, y, 65, 8, None), match))
            actions.append(("home" + label, (302, 498, 65, 4, None), vk["launcher_sample"]))
    for name, action, match in actions:
        if name == "return" and locate_drawer_home:
            _, _, fmt, _, rgb = vk["snapshot"](work)
            row = drawer_home_row(fmt, rgb)
            action = (302, row, *action[2:])
            print("VM drawer Home button row", row, flush=True)
        timing = samples[match]
        result = measure(work, *action, match=timing, origin=origin)
        second = name in ("settings2", "tapSettings") and os.environ.get("J72T_VM_FILES_TEST") == "1"
        final = settings_uncovered if second else match
        seq = expect(name, final, seq)
        stats[name] = result
        if checkpoint and name in ("return", "leave", "fileexit"):
            checkpoint()
        channel = "VM swipe" if name.startswith(("open", "close")) else "VM touch"
        if name.startswith(("apps", "settings", "leave")):
            channel = "VM app"
        if name.startswith("file"):
            channel = "VM Files"
        if name.startswith(("tap", "home")):
            channel = "VM shortcut"
        print(channel, name, json.dumps(result, sort_keys=True), flush=True)
        if name == "return" and os.getenv("J72T_VM_PINCH_TEST") == "1":
            pinch_input(stream, True)
            seq = expect("spread", spread_header, seq)
            print("VM pinch header enlarged", flush=True)
            pinch_input(stream, False)
            seq = expect("pinch", vk["launcher_sample"], seq)
            print("VM pinch header restored", flush=True)
        if channel == "VM shortcut" and result.get("match_ms") is None:
            raise RuntimeError("Missed direct shortcut window for " + name)
    if quick:
        print("VM direct shortcuts verified", flush=True)
    with (output / "input.json").open("x") as out:
        json.dump(stats, out, indent=2)
    print("VM H4 app drawer and Home verified", flush=True)
    result = None
    if os.getenv("J72T_VM_DISPLAY_CYCLE") == "1":
        cycle = runpy.run_path(str(here / "check-h4-cycle.py"))
        result = cycle["cycle"](work, stream, command, ring, vk["snapshot"], expect,
                                vk["launcher_sample"], drawer, measure, samples, origin,
                                checkpoint=checkpoint if os.getenv("J72T_VM_BOUND_TABLET") == "1" else None)
        if os.getenv("J72T_VM_BOUND_TABLET") == "1":
            checkpoint(audit=True)
        if os.getenv("J72T_VM_CAMERA"):
            before = vk["snapshot"](work)[0]
            measure(work, 184, 392, 150, 4, 115, match=drawer_sample, origin=origin)
            seq = expect("cameraDrawer", drawer, before)
            measure(work, 118, 89, 65, 6, None, origin=origin)
            # Allow a short Toast to clear before checking the underlying launcher.
            seq = expect("cameraReturn", drawer, seq)
            if checkpoint:
                checkpoint(camera=True)
            measure(work, 302, 498, 65, 4, None, origin=origin)
            expect("cameraHome", vk["launcher_sample"], seq)
            print("VM Camera2 launcher restored", flush=True)
    if os.getenv("J72T_VM_RECORD_TOUR") == "1":
        combined = (result is not None and os.getenv("J72T_VM_CAMERA") and os.getenv("J72T_VM_AUDIO_WAKE")
                    and os.getenv("J72T_VM_CLOCK_CANVAS") and os.getenv("J72T_VM_PCM"))
        submitted = (result is not None and os.getenv("J72T_VM_BOUND_TABLET") == "1"
                     and os.getenv("J72T_VM_SUBMITTED_PCM") in ("1", "steady", "active") and os.getenv("J72T_VM_PCM"))
        if not quick or len(stats) != 22 or (os.getenv("J72T_VM_POWER") and not (combined or submitted)):
            raise ValueError("Tour requires a standard shortcut run or completed combined checks")
        if checkpoint:
            checkpoint()
        tour = runpy.run_path(str(here / "record-h4-tour.py"))
        tour["capture"](work, output / "recording", stream)
        print("VM gesture tour captured", flush=True)
    return result


def run(work, destination, origin=None, ring=None, checkpoint=None, *, focus_delivered=False,
        locate_drawer_home=False):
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
                return check(work, destination, origin, stream, ring, checkpoint,
                             focus_delivered=focus_delivered, locate_drawer_home=locate_drawer_home)
            finally:
                # Allow the harness to scan retained logd data before guest RAM is released.
                command(stream, "quit")


if __name__ == "__main__":
    os.umask(0o077)
    run(Path.cwd(), Path(sys.argv[1]))
