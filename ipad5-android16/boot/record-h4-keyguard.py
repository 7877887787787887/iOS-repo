"""Film the default lock screen in a new, credential-free H4 snapshot.

This visual test is separate from the SystemUI identity and focus audit.
It sends only ordinary USB tablet gestures. It never changes guest settings.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import sys
import time

HERE = Path(__file__).resolve().parent
tour = runpy.run_path(str(HERE / "record-h4-tour.py"))
vk, command = tour["vk"], tour["command"]
nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
decoder = runpy.run_path(str(HERE / "read-vm-logd.py"))
GUESTS = {
    "45a9c179f59f1aa0cce4f0a9bbeb7f4fae16ac481f00ea8eb0e67e39fb7a1a12": "635",
    "82bf94fd44f2baafd4f91e5e29780c05699f3c02743653cc94311870b25b7213": "638",
    "326b1ed7ed8b77398817a1771e52bd068b339d830c607a429003287b5f0c731c": "639",
    "cd34a6844f25a4c43853aa072366c6358f06b139a26fe5ec078960684b042c12": "640",
    "19f17ac84ba0257abd387f7f4875f9829775647b2d58569aa6c579625c2273a9": "641",
    "8f00a0d6f881e8354b76caf8f0f344afdcbbcdb3715367cfde3c1a30187ce0f2": "642",
    "515de5f160ec5ee03d780c34ad149ba105813478808ee733d8ae4702a649a5b2": "646",
    "252b423563aee2c4eefacc472bf7449ed05d2adba8e6985e348d2db5f414a017": "647",
    "62f6589e5c8f8d8046de025dd4adaf76520684a2f24319fd2895c3e5d9f25a02": "648",
    "75f4701cff0b5397eb6e107739c33069773991654a9bd56c88a79ee675516e9d": "649",
    "10c499db8350ed0bb03156319d255e65bf3d482883c55f631f6c77389f457369": "650",
    "ec9247685efd523952f17af7d2e7fce82e14660523da40076e47c6f17cba9f57": "651",
    "10c7c7827610443d71e57ab8acfc95351f0c5b6ea26d25e0c55dac7cd47c0ef3": "652",
    "45b1c78c0ce032afb2179109dc464fc1c69a060a4d39d20f7ca043cd2b835f6e": "654",
    "e33465b7de941a89a74c1d1d18e28a133ef53a36ea5afb701e61d9e6c8990203": "656",
    "a1cd8d4d50adeb0d5c8fd156e6c3595f0ff293adfdb8d2095661ca33d4aff72e": "658",
    "fbfa863b952a9ce8db82cb2bf36f5b495709f22d5f40750ab1ece09b75108392": "659",
    "43e20b58616b87e430ea983dd1b647faed4860fca2d0dd339d91452d608825c6": "660",
    "6790919b95f7a316e1e35f3416a3fca927ec81b79c6ac48e29156d691fd1a3cb": "661",
    "65c8b811c89ad636d5a67fb774893349fa1818949554010de63ec97615476098": "662",
    "508b9641a738277e5a7d3f23fce343024482286d648a44b065b2785a115edc23": "664",
    "851ee9a86c1ab8a31fe27413775a9db160e3f43aba3fcb382d511e6573d887df": "665",
    "f19d4957d45ba5d8dc9f90d2f05ad8502c288368db98d57e1a0399c724b0bd3c": "667",
    "99ae0248cb5866e0499030b616fc95bca4168ed38d324a6b59ec935ce833d8f8": "668",
    "d7cd06ac747dfc1c9bfa822af441f6ca8efcde4d0f71796bde794808f3469c86": "669",
    "f43266dbd33ee447c7c8b41dbe145b848a145958841eaf11fc1b5bcf239845a8": "670",
    "c065c1512cdfdadfad2514f86992b4afd31c866e66c5c3c33032e6eb51e20d36": "671",
    "5cde268b92091d68610d44d636b83ec17926457380ae908edc22e2866a27eeb1": "673",
    "66d9ea8a02a6fa66f94be26a5f8c6a0f27a1ac69bae9523b0d2087354b38a155": "675",
    "7c558c343efc4398c6f7f9e39ff640d240726bfffe7b798327eb6b0983720e81": "676",
    "6e07bb357e4b13c306efbc3d9ffe463969d5091d4324584e94aa0fc090e9195f": "677",
    "8e1ff64dd6f8c7e1624b6182cb40bcb557453003838b675f9fb50e3ba3aee65f": "678",
    "2e8b8aac1e3b7ff6e95bcb675df608837931e5ef658f636e7e3e8b3090d62dde": "679",
    "ab0ac43889534664339565667718c52612002800ab1c4afe9b36407de13850c8": "681",
    "fa007786983495322083af353374daf7a57ebdd783e843fe391756fa121fe038": "683",
    "81c2342ab1f2d9e23c34eac96bd5c970ea291df06f195f103af5fdcd2defdf61": "685",
    "6624e6c4867467e7c0e2dd64b2aa338f3fc158ffc1dd7cd30187c1cd2682479e": "686",
    "8e92d63aee88fa4fa56ff4f778694eb75c303af889213698c67242092511d922": "687",
    "8da59967d60a68893aa46bdcecafcef313624b009bc1531d29b569e77cc8532c": "688",
    "df7fde4416136532db94dd7d517ac082fbc2e828a49d8b33b1d1c1183066c181": "691",
    "8ca8e15230e65ee2f44a1a21d5c626e83b16a14d4e7a0acf83100c34add3dd8e": "693",
    "2ce8d800beb7a56fe5f986e55d47bbb0c0a6d386b464271985fce316b75c3804": "695",
    "9371bb85648649d686a0120464178d7e690d3ab89d3113317be30575d6f91d38": "696",
    "6a3d10c20477d82ed00d27c93546bf05df823703c48fe16488b9b94acb74141e": "697",
    "50816a6c84b7c16657efe6e7f29730fddf96644694c20da95cd4891726c1535f": "698",
    "9bbbf8421a20f9230421494af9ce30daf97d0e7671ebaf8a567fce45a0b44b0a": "699",
    "2ce73846d009be3fecd1e2699763a25f626112f7b7120be50fb1d3cbeb126d07": "700",
    "f9331880b3b6908324243a6956f58a01841db3986b11fe77f1bab9e64e9e9ee5": "701",
    "c1d2eebbd82c37f333997f62b75db350e305f6afee16dff2e2798aeb89b137a4": "702",
    "911f4218986235353e177c760db020824112475c7308d29f8873e68d3f1ec6eb": "703",
    "73ab3a68cc2f5ce3c17d2e02f1a0d67ad2b833a239797eeaa4c0cbf53801db9c": "704",
    "511e0b1df55aba8991214443eada8723ed6a314bb2b329bba1d8b4142d0359b7": "705",
    "b73d954b62cc09c3a059ddd24fda73fb13a80a6e3006fb2296a3ec1e0ca501b4": "707",
    "5edac2a44eed4f8a7d7194c11a504d2fd2afb1346807fd6816abbf28a121a4f8": "709",
    "2ade717a0f70b9f93f041f1fd92ea1c9e306e7d04bd55c16b8758cd01ac8e5db": "710",
    "233109cee4bc600019425c42f049280d9fa8060a320529421d289a14f0c21562": "711",
    "d6da5bd07e80e9d5cb1e521b82c0f81f6f6c0e1177ac7d0965e1d3bf61d45e50": "712",
    "c988a56c368ba25beee9f068d48327b1598c5d2dae30a11b1cf77a2d66c0fd69": "714",
    "70a7351f70fa93ca14fa991577b65d7302ed041e48a9a863cb1fbb10fbd2ca97": "715",
}


def lock_screen(fmt, rgb, trial=None):
    # Two rectangles on the fixed first-boot clock and the swipe prompt.
    # The small icon between them may animate independently.
    def digest(x, y, right, bottom):
        return hashlib.sha256(b"".join(rgb[(r*384+x)*3:(r*384+right)*3]
                                       for r in range(y, bottom))).hexdigest()

    # The direct painter uses integer premultiplied blending. Its clock and
    # prompt have a different raster from the SwiftShader client target.
    if trial in ("654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
        return (fmt == "AR24" and len(rgb) == 384 * 512 * 3
                and digest(130, 477, 250, 491) == "d61cec06cc030ef415ec85c41772cb22a6f07ab8c121ae099051ce0bc2f529fb"
                and digest(125, 185, 265, 359) == "473a1517c8fbb25d548a514b42af61a259de64d51f5461362fd33e6843bda7ac")
    return (fmt == "AR24" and len(rgb) == 384 * 512 * 3
            and digest(130, 477, 250, 491) == "e748e6870d1eedf0cfab924f467ff48d73607a64228eb38105ea7e3c0486cbe7"
            and digest(125, 185, 265, 359) == "3f145ab4ab51471c8d22ba86a4d042f04d7b8c2ab07745d6be16c5e71f31aae0")


def swipe(stream, now, until):
    def send(*events):
        command(stream, "input-send-event", events=events)

    def key(down):
        return dict(type="btn", data=dict(button="left", down=down))

    def pos(axis, value, maximum):
        return dict(type="abs", data=dict(axis=axis, value=round(value * 32767 / maximum)))

    start = now()
    points = [(start, 192, 410)]
    send(pos("x", 192, 383), pos("y", 410, 511), key(True))
    try:
        for step in range(1, 21):
            until(start + .015 * step)
            y = 410 - step * 16
            points.append((now(), 192, y))
            send(pos("y", y, 511))
        until(start + .315)
    finally:
        send(key(False))
    return ("Swipe", points, now())


def storage_trace(mem):
    """Report retained printk checkpoints for troubleshooting only, never boot proof."""
    header = b"\xff\xff?"
    anchor = header + b"Run /j72t-preinit as init process"
    hits = decoder["literal_offsets"](mem, anchor, 0)
    start = next(hits, None)
    if start is None or next(hits, None) is not None:
        return []
    ring = mem[start:start+524288]
    if not ring.startswith(anchor):
        return []
    names = (b"image-check", b"temporary-storage", b"restore-templates", b"image-mounts",
             b"attach-data", b"attach-metadata", b"verify-writable", b"detach-volatile",
             b"preinit-cleanup")
    pattern = re.escape(header + b"J72t Android: ") + rb"((?:failed-)?(?:" + b"|".join(names) + rb"))(?![a-z0-9-])"
    return [m[1].decode("ascii") for m in re.finditer(pattern, ring)]


def record(window, mem, stream, dest, origin, trial):
    frames, pixels, times, events, formats = [], [], [], [], []
    locked = checked = home = None

    def now():
        return time.monotonic() - origin

    def until(target):
        nonlocal locked, home
        while now() < target:
            seq = int.from_bytes(window[:4], "little")
            if seq and not seq & 1 and (not frames or seq > frames[-1][1]):
                frame = vk["sample"](window)
                if frame:
                    seq, _, fmt, guest, rgb = frame
                    stamp = now()
                    if len(frames) >= 600 or (frames and seq*2 <= frames[-1][1]):
                        raise ValueError("Unexpected preview sequence")
                    frames.append((stamp, seq*2))
                    times.append(round(guest * 1e9))
                    pixels.append(rgb)
                    formats.append(fmt)
                    if locked is None and lock_screen(fmt, rgb, trial):
                        locked = stamp
                    if events and home is None and vk["launcher_sample"](fmt, rgb):
                        home = stamp
                        print("Rendered Home", home, flush=True)
            time.sleep(.002)

    if trial in ("640", "641", "642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
        freq = runpy.run_path(str(HERE / "h4-vm-frequency.py"))
        khz = json.loads(Path("frequency.json").read_text())[0]
        until(3.7)
        registered = freq["observe_registration"](mem, decoder, khz, origin)
        print("Guest CPU policy", khz, "kHz observed at", registered, flush=True)
    until(19.5)
    while now() < 29 and checked is None:
        try:
            nav["require_boot"](mem, decoder)
            checked = now()
            print("Enforcing boot confirmed", checked, flush=True)
        except ValueError:
            until(now() + .25)
    if checked is None:
        print("Retained preinit checkpoints", storage_trace(mem), flush=True)
        raise ValueError("No enforcing boot before input")
    while locked is None and now() < 40:
        until(now() + .05)
    if locked is None:
        raise ValueError("No initial swipe prompt")
    # Both 250 and 750 ms proved too early on some cold boots. Retain
    # the settling interval, but don't impose an unrelated 24 s floor.
    # Check the prompt again before each swipe after enforcing boot.
    until(locked + 1.4)
    for attempt in range(2):
        if not lock_screen(formats[-1], pixels[-1], trial):
            break
        print("Swipe", attempt+1, now(), flush=True)
        events.append(swipe(stream, now, until))
        deadline = now() + 2.1
        if trial in ("654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
            # Keep the full retry timeout on a missed swipe. A matched
            # Home still has to remain ready through the settling hold.
            while home is None and now() < deadline:
                until(min(deadline, now() + .01))
        else:
            until(deadline)
        if home is not None or not lock_screen(formats[-1], pixels[-1], trial):
            break
    # The first launcher animation finishes the taskbar after the icons.
    # Wait for the complete raster, even when that takes us past the goal.
    while home is None and now() < 46:
        until(now() + .05)
    if home is not None:
        # Keep the extra wait visible on the recording and in the deadline.
        wait = .95 if trial in ("646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") and os.environ.get("J72T_VM_SETTLE_HOME") == "1" else .5
        until(home + wait)
    data = dict(trial=trial, frames=frames, guest_ns=times, locked=locked, boot_checked=checked,
                home=home, events=events, duration=now())
    if trial in ("640", "641", "642", "646", "647", "648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
        data.update(policy_khz=khz, policy_registered=registered)
    if home is None or not vk["launcher_sample"](formats[-1], pixels[-1]):
        tour["save_capture"](dest, data, pixels)
        raise ValueError("No stable Home after the swipe")
    output = dest / "tour"
    output.mkdir(mode=0o700)
    try:
        start = tour["record"](window, stream, output, first_launch=True, stock_drawer=True,
                               charger_until=origin+56.5 if trial in ("654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") else None)
    except ValueError:
        data["incomplete"] = True
        tour["save_capture"](dest, data, pixels)
        raise
    data["duration"] = start - origin
    tour["save_capture"](dest, data, pixels)
    tour["save_timing"](output, lambda offset, size: mem[offset:offset + size])
    if os.getenv("J72T_VM_REOPEN") == "1":
        if trial not in ("677", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715") or os.getenv("J72T_VM_PANEL_TIMING") != "1":
            raise ValueError("Reopen test needs a matched Files comparison with commit timing")
        again = dest / "reopen"
        again.mkdir(mode=0o700)
        tour["record"](window, stream, again, first_launch=True, stock_drawer=True, reopen=True)
        tour["save_timing"](again, lambda offset, size: mem[offset:offset + size])
    print("Tour recorded. Review the frames and run the separate exit checks.", flush=True)


def main(origin, dest):
    work = Path.cwd()
    if (not 0 <= time.monotonic() - origin < 5 or work.parent != Path("/dev/shm")
            or not re.fullmatch(r"j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not all((work / name).is_file() for name in
                       ("adbe-preview", "input-enabled", "touch-enabled", "preview-enabled", "h4-selftest"))):
        raise ValueError("Expected a newly launched private H4 guest")
    trial = GUESTS[hashlib.sha256((work / "guest.gz").read_bytes()).hexdigest()]
    if (os.getenv("J72T_VM_LAUNCH_TIMING") == "1") != (trial in ("667", "668", "669", "670")):
        raise ValueError("Use launcher sampling only with the VM timing guest")
    endpoint = work / "state.sock"
    while not endpoint.exists() and time.monotonic() - origin < 5:
        time.sleep(.01)
    if endpoint.is_symlink() or not endpoint.is_socket() or endpoint.stat().st_uid != os.getuid():
        raise ValueError("Invalid private QMP socket")
    dest.mkdir(mode=0o700)
    os.environ.pop("J72T_VM_HOME_COMPOSER", None)
    if trial in ("648", "649", "650", "651", "652", "654", "656", "658", "659", "660", "661", "662", "664", "665", "667", "668", "669", "670", "671", "673", "675", "676", "677", "678", "679", "681", "683", "685", "686", "687", "688", "691", "693", "695", "696", "697", "698", "699", "700", "701", "702", "703", "704", "705", "707", "709", "710", "711", "712", "714", "715"):
        os.environ["J72T_VM_HOME_COMPOSER"] = "1"
    for name in ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "CLOCK_CANVAS"):
        os.environ["J72T_VM_" + name] = "1"
    with nav["guest_memory"](work) as mem, socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(str(endpoint))
        with sock.makefile("rwb", buffering=0) as stream:
            if "QMP" not in json.loads(stream.readline()):
                raise ValueError("Invalid QMP greeting")
            command(stream, "qmp_capabilities")
            if not command(stream, "query-status")["running"]:
                raise ValueError("Guest stopped")
            with memoryview(mem)[vk["OFFSET"]:vk["OFFSET"] + vk["SIZE"]] as window:
                record(window, mem, stream, dest, origin, trial)


if __name__ == "__main__":
    os.umask(0o077)
    main(int(sys.argv[1])/1e9, Path(sys.argv[2]))
