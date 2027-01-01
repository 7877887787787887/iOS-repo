"""Test Android's on-screen keyboard with synthetic taps on a disposable H4 guest."""
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import socket
import struct
import sys
import threading
import time

HERE = Path(__file__).resolve().parent
nav = runpy.run_path(str(HERE / "test-h4-prime-navigation.py"))
ui = runpy.run_path(str(HERE / "check-h4-systemui.py"))
tour = runpy.run_path(str(HERE / "record-h4-tour.py"))
inputs = runpy.run_path(str(HERE / "h4-input-check.py"))
vk = tour["vk"]
CLOCK = ((125, 433), (311, 395), (294, 357), (125, 433), (277, 395))
DELETE = (365, 357)
CLOCK_ICON = "3687b134d255084ecf214cf0564e9cf0783e11ab26aab931bbf478072275419e"
CLOCK_LABEL = "8a3978790493781a6c443502c1c5107699a3f8b92860643ac061f5d77321f4fa"


def region(rgb, x1, y1, x2, y2):
    return hashlib.sha256(b"".join(rgb[(384*y+x1)*3:(384*y+x2)*3]
                                   for y in range(y1, y2))).hexdigest()


def keyboard(fmt, rgb, text):
    """Match reviewed LatinIME rows and the centered query left of the blinking caret."""
    if fmt != "AR24" or len(rgb) != 384*512*3 or vk["striped_frame"](rgb):
        return False
    keys = region(rgb, 2, 345, 344, 457)
    if text == "":
        return (keys == "e571cf688bc6f5369c22b75d27380c4a91c5612394b5cfe05a4ad7236d2cc0cb"
                and region(rgb, 174, 30, 190, 44) ==
                "a4160077f85f339a398479396f7dd3b62981402144dd3bb1b034bbcb50f88071"
                and region(rgb, 51, 71, 88, 123) ==
                "3eaf8933995c1db9d673ab8a0b60cbf408614cb80b03929484a5115ee88431e1")
    query = {
        "Clock": "919775f170db45e337cbde581d5186a90ca2deac671091154cd9abd2f1cdbe00",
        "Cloc": "7bff786b4079353938425d58b2d77e8882cce1745a57f10620429955f435d93a",
    }
    return (keys == "fd61d20a53b55e16fb4a72ffd88d2dcca8316dd07bfc1762a8ea5c14e5335d84"
            and region(rgb, 171, 30, 199, 44) == query[text]
            and region(rgb, 44, 106, 340, 129) == CLOCK_LABEL)


def clock_result(fmt, rgb, prefix):
    """Match the query, icon and label in one frame, even during key-up."""
    if fmt != "AR24" or len(rgb) != 384*512*3 or vk["striped_frame"](rgb):
        return False
    if prefix:
        # Exclude the blinking caret and the still-highlighted L key.
        query = region(rgb, 176, 30, 196, 44) == (
            "8c7b967f2728a22e7f48669a1ea9cdbeac0b6fe7e4fbf630ffbc49125b19c14e")
    else:
        query = keyboard(fmt, rgb, "Clock")
    return (query and region(rgb, 51, 71, 88, 123) == CLOCK_ICON
            and region(rgb, 44, 106, 340, 129) == CLOCK_LABEL)


def verify_clock(rows, focus, server, after):
    """Require one launcher choice, the clock's first display, and delivered focus."""
    requests, displayed = set(), set()
    for uid, pid, seq, _, msg in rows:
        if (uid, pid) != (1000, server) or seq <= after:
            continue
        if msg.startswith(b"START u0 ") and b"cat=[android.intent.category.LAUNCHER]" in msg:
            if not re.search(rb" cmp=com\.android\.deskclock/\.DeskClock[ }]", msg):
                raise ValueError(f"Unexpected launcher target at sequence {seq}")
            requests.add(seq)
        if msg.startswith(b"Displayed com.android.deskclock/.DeskClock for user 0: +"):
            displayed.add(seq)
    if len(requests) != 1 or len(displayed) != 1:
        raise ValueError("Missing or ambiguous Clock launch")
    start, shown = requests.pop(), displayed.pop()
    entered = {seq for seq, action, channel in focus
               if action == b"Focus entering " and seq > start
               and re.fullmatch(rb"[0-9a-f]+ com\.android\.deskclock/com\.android\.deskclock\.DeskClock",
                                channel)}
    if shown <= start or not entered:
        raise ValueError("Clock display or focus unconfirmed")
    return start, shown, min(entered)


def keyboard_history(mem, server):
    """Check for am_proc_start split inside its tag on a 16 KiB boundary."""
    decoder = ui["decoder"]
    name = b"com.android.inputmethod.latin"
    events = sorted(set(decoder["process_events"](mem, server, name)))
    if len(events) != 1 or events[0][2:] != (None, None, None):
        return events
    bound, pid = events[0][:2]
    header, page = decoder["HEADER"], 16384
    service = b"{" + name + b"/" + name + b".LatinIME}"
    tag = struct.pack("<I", 30014)
    matches = []
    # Require an independent, intact text start with the same thread, PID,
    # service and app UID, followed by the previously validated bind.
    prefix = b"\x04ActivityManager\0Start proc %d:" % pid + name + b"/u0a"
    for pos in decoder["literal_offsets"](mem, prefix, header.size):
        text = header.unpack_from(mem, pos-header.size)
        uid, source, thread, seq, sec, ns, size = text
        if ((uid, source) != (1000, server) or not 0 < thread < 4194304 or not 0 < seq < bound
                or not sec or ns >= 10**9 or not len(prefix) < size <= 4068
                or (pos-header.size)//page != (pos+size-1)//page):
            continue
        body = mem[pos:pos+size]
        match = re.fullmatch(rb"([0-9]{1,5}) for service " + re.escape(service) + rb"\0",
                             body[len(prefix):])
        if not match or int(match[1]) >= 90000:
            continue
        app = 10000 + int(match[1])
        binary = tag + struct.pack("<BBBiBiBi", 3, 6, 0, 0, 0, pid, 0, app)
        for item in (name, b"service", service):
            binary += struct.pack("<BI", 2, len(item)) + item
        for edge in range(page, len(mem)+1, page):
            for cut in (1, 2, 3):
                if mem[edge-cut:edge] != tag[:cut]:
                    continue
                start = edge-cut-header.size
                fields = header.unpack_from(mem, start)
                u, p, tid, n, s, frac, width = fields
                if ((u, p, tid) != text[:3] or width != len(binary) or not 0 < n < seq <= n+16
                        or frac >= 10**9 or not 0 <= (sec-s)*10**9 + ns-frac <= 200000000):
                    continue
                tail = binary[cut:]
                for base in range(0, len(mem)-len(tail)-header.size, page):
                    if base == edge-page or mem[base:base+len(tail)] != tail:
                        continue
                    following = header.unpack_from(mem, base+len(tail))
                    a, b, t, index, stamp, nanos, length = following
                    if ((a, b) == (1000, server) and 0 < t < 4194304 and seq < index <= n+64
                            and nanos < 10**9 and 0 <= (stamp-sec)*10**9+nanos-ns <= 200000000
                            and 0 < length <= 4068 and base+len(tail)+header.size+length <= len(mem)
                            and mem[start:edge] == header.pack(*fields)+tag[:cut]
                            and mem[pos-header.size:pos+size] == header.pack(*text)+body
                            and mem[base:base+len(tail)+header.size] == tail+header.pack(*following)):
                        matches.append((n, pid, app, b"service", service))
    return matches + events if len(matches) == 1 else events


def verify_ime(rows, server, events=None):
    """Require a single keyboard service launch with no retained death or restart."""
    starts = set()
    for uid, pid, seq, _, msg in rows:
        if (uid, pid) != (1000, server) or b"com.android.inputmethod.latin" not in msg:
            continue
        match = re.match(rb"Start proc ([1-9][0-9]{0,6}):com\.android\.inputmethod\.latin/", msg)
        if match and b".LatinIME}" in msg:
            starts.add((seq, int(match[1])))
        if any(key in msg for key in (b"has died", b"crashed service", b"ANR in", b"Killing ")):
            raise ValueError(f"Keyboard restart or fault at sequence {seq}")
    if events is not None:
        # A text start can straddle noncontiguous pages. Verify the complete
        # binary start and bind, and reject conflicting text evidence.
        history = sorted(set(events))
        if (len(history) != 2 or history[0][0] >= history[1][0]
                or history[0][1] != history[1][1] or history[0][3:] != (
                    b"service", b"{com.android.inputmethod.latin/com.android.inputmethod.latin.LatinIME}")
                or history[1][2:] != (None, None, None) or len(starts) > 1
                or any(pid != history[0][1] for _, pid in starts)):
            raise ValueError("Missing or conflicting keyboard process history")
        return history[0][1]
    if len(starts) != 1:
        raise ValueError("Missing or multiple keyboard service starts")
    return starts.pop()[1]


def ime_shown(rows):
    """Tie Android's IME show acknowledgment to Launcher3's user-initiated request."""
    pending, shown = set(), set()
    for uid, pid, _, level, msg in sorted(set(rows), key=lambda row: row[2]):
        if not 10000 <= uid < 100000 or not 0 < pid < 4194304 or level != 4:
            continue
        match = re.fullmatch(rb"com\.android\.launcher3:([a-f0-9]+): (.+)", msg.rstrip())
        if not match:
            continue
        key = uid, pid, match[1]
        if match[2] == b"onRequestShow at ORIGIN_CLIENT reason SHOW_SOFT_INPUT fromUser true":
            pending.add(key)
        elif key in pending:
            if match[2] == b"onShown":
                shown.add(key)
                pending.remove(key)
            if match[2].startswith((b"onFailed", b"onCancelled", b"onTimeout")):
                pending.remove(key)
    return shown


def reissued_ime_shows(rows, server):
    """Match the replacement token from ImeInsetsSourceProvider.getControl()."""
    events = sorted(set(rows), key=lambda row: row[2])
    confirmed = {}
    for start, cancel, retry, finish in zip(events, events[1:], events[2:], events[3:]):
        uid, pid, seq, level, msg = start
        if not (10000 <= uid < 100000 and 0 < pid < 4194304 and level == 4
                and 0 < seq < cancel[2] < retry[2] < finish[2] <= seq + 1024
                and retry[2] - cancel[2] <= 16):
            continue
        client = re.fullmatch(rb"com\.android\.launcher3:([a-f0-9]{1,8}): onRequestShow at "
                              rb"ORIGIN_CLIENT reason SHOW_SOFT_INPUT fromUser true\n?", msg)
        if not client or cancel != (1000, server, cancel[2], 4, b"com.android.launcher3:" + client[1]
                                    + b": onCancelled at PHASE_WM_POST_LAYOUT_NOTIFY_CONTROLS_CHANGED"):
            continue
        if retry[:4] != (1000, server, retry[2], 4):
            continue
        replacement = re.fullmatch(rb"system_server:([a-f0-9]{1,8}): onRequestShow at ORIGIN_SERVER "
                                   rb"reason CONTROLS_CHANGED fromUser false\n?", retry[4])
        if not replacement or replacement[1] == client[1]:
            continue
        if finish == (uid, pid, finish[2], 4, b"system_server:" + replacement[1] + b": onShown"):
            confirmed[finish[2]] = uid, pid, client[1]
    return confirmed


def repeated_finish(rows, seen, server, after):
    """Identify a contradictory second show. This is never a clean acknowledgment."""
    if len(seen) != 1:
        return None
    uid, pid, first = next(iter(seen))
    history = {}
    for writer, proc, seq, level, msg in sorted(set(rows), key=lambda row: row[2]):
        match = re.fullmatch(rb"com\.android\.launcher3:([a-f0-9]+): (.+)", msg.rstrip())
        if match and seq > after and match[1] != first and level == 4:
            history.setdefault(match[1], []).append((seq, writer, proc, match[2]))
    if len(history) != 1:
        return None
    token, events = next(iter(history.items()))
    if len(events) != 4 or len({row[0] for row in events}) != 4:
        return None
    request, cancel, shown, success = (row[1:] for row in events)
    if (request == (uid, pid, b"onRequestShow at ORIGIN_CLIENT reason SHOW_SOFT_INPUT fromUser true")
            and cancel[:2] == (uid, pid)
            and cancel[2] in (b"onCancelled at PHASE_CLIENT_ON_CONTROLS_CHANGED",
                              b"onCancelled at PHASE_CLIENT_ANIMATION_CANCEL")
            and shown == (uid, pid, b"onShown")
            and success == (1000, server, b"setFinished on previously finished token at "
                                          b"PHASE_NOT_SET with STATUS_SUCCESS")):
        return token, cancel[2], tuple(row[0] for row in events)
    return None


def ime_hidden(rows, seen, server, ime):
    """Require a new hide after the confirmed Launcher show, before refocusing."""
    shown = set()
    pending = set()
    rows = sorted(set(rows), key=lambda row: row[2])
    reissued = reissued_ime_shows(rows, server)
    for uid, pid, seq, level, msg in rows:
        if reissued.get(seq) in seen:
            shown.add((uid, pid))
        if level != 4:
            continue
        match = re.fullmatch(rb"(com\.android\.launcher3|system_server):([a-f0-9]+): (.+)", msg.rstrip())
        if not match:
            continue
        origin, token, detail = match.groups()
        key = origin, token
        if origin == b"com.android.launcher3":
            if detail == b"onShown" and (uid, pid, token) in seen:
                shown.add((uid, pid))
            if (uid, pid) in shown and detail == (
                    b"onRequestHide at ORIGIN_CLIENT reason HIDE_SOFT_INPUT_BY_INSETS_API fromUser false"):
                pending.add(key)
        elif pending and (uid, pid) == (1000, server) and detail == (
                b"onRequestHide at ORIGIN_SERVER reason IME_REQUESTED_CHANGED_LISTENER fromUser false"):
            pending.add(key)
        if key in pending and ((uid, pid) in shown or (pid == ime and 10000 <= uid < 100000)):
            if detail == b"onHidden":
                return True
            if detail.startswith((b"onFailed", b"onCancelled", b"onTimeout")):
                pending.remove(key)
    return False


def dismissed(fmt, rgb):
    # Launcher3 returns to the app grid on an empty query. Wait for the
    # placeholder and unobstructed lower drawer before starting a new search.
    return (fmt == "AR24" and len(rgb) == 384*512*3 and not vk["striped_frame"](rgb)
            and region(rgb, 171, 30, 199, 44) ==
            "22fe318ddc08bca4334485453bf4afa81685bf0195dd71485527509cf41ecfc5"
            and region(rgb, 51, 71, 88, 123) ==
            "3eaf8933995c1db9d673ab8a0b60cbf408614cb80b03929484a5115ee88431e1"
            and region(rgb, 2, 345, 344, 457) ==
            "2347a6f98813bdccf68d6e1bf22e2f79029b301be70244b8f9c5bacc2116545a")


class Recording:
    """Retain only synthetic test frames from confirmed Home through final focus."""
    def __init__(self, window):
        self.window = window
        self.frames, self.pixels, self.events = [], [], []
        self.stop = threading.Event()
        self.worker = threading.Thread(target=self.sample, daemon=True)
        self.error = None

    def start(self, rgb, sequence):
        self.origin = time.monotonic()
        self.frames.append((0., sequence))
        self.pixels.append(rgb)
        self.worker.start()

    def sample(self):
        try:
            while not self.stop.wait(.004):
                seq = int.from_bytes(self.window[:4], "little")
                if seq & 1 or seq//2 <= self.frames[-1][1]:
                    continue
                sample = vk["sample"](self.window)
                if sample and sample[0] > self.frames[-1][1]:
                    if len(self.frames) >= 900:
                        raise ValueError("Recording exceeded the preview limit")
                    self.frames.append((time.monotonic() - self.origin, sample[0]))
                    self.pixels.append(sample[-1])
        except Exception as error:
            self.error = error

    def finish(self):
        self.stop.set()
        if self.worker.ident is not None:
            self.worker.join()
        if self.error:
            raise self.error

    def save(self, output):
        output.mkdir(mode=0o700)
        data = dict(duration=time.monotonic() - self.origin, events=self.events,
                    frames=[(t, seq*2) for t, seq in self.frames])
        tour["save_capture"](output, data, self.pixels)


def exercise(stream, window, origin, mem, recording=None, *, prefix=False):
    def cmd(action, **kwargs):
        return tour["command"](stream, action, **kwargs)

    if "QMP" not in json.loads(stream.readline()):
        raise ValueError("Missing QMP greeting")
    cmd("qmp_capabilities")
    if not cmd("query-status")["running"]:
        raise ValueError("Guest stopped")

    last = 0

    def expect(label, match, timeout=7):
        nonlocal last
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                last, _, fmt, _, rgb = vk["next_sample"](window, last, deadline)
            except TimeoutError:
                break
            if match(fmt, rgb):
                elapsed = time.monotonic() - origin
                print(f"{label} at {elapsed:.4f} s, frame {last}", flush=True)
                return elapsed, rgb
        raise TimeoutError("Missing fresh frame for " + label)

    def touch(x, y, *, swipe=False, label="Key"):
        def axis(name, value, maximum):
            return dict(type="abs", data=dict(axis=name, value=round(value*32767/maximum)))

        def button(down):
            return dict(type="btn", data=dict(button="left", down=down))

        points = []
        if recording:
            points.append((time.monotonic() - recording.origin, x, y))
        cmd("input-send-event", events=[axis("x", x, 383), axis("y", y, 511), button(True)])
        try:
            if swipe:
                for i in range(1, 13):
                    time.sleep(.012)
                    row = round(y+(115-y)*i/12)
                    if recording:
                        points.append((time.monotonic() - recording.origin, x, row))
                    cmd("input-send-event", events=[axis("y", row, 511)])
                time.sleep(.012)
            else:
                time.sleep(.07)
        finally:
            cmd("input-send-event", events=[button(False)])
        if recording:
            recording.events.append((label, points, time.monotonic() - recording.origin))

    _, home = expect("Home", vk["launcher_sample"], 55)
    if recording:
        recording.start(home, last)
    nav["require_boot"](mem, ui["decoder"])
    print(f"SELinux enforcing and boot completion observed by {time.monotonic() - origin:.4f} s",
          flush=True)
    record = ui["service_record"](mem)
    if not ui["launcher_focused"](mem, *record[:2]):
        raise ValueError("Launcher lacks focus")
    print(f"Launcher focus at {time.monotonic() - origin:.4f} s", flush=True)
    touch(184, 392, swipe=True, label="Apps")
    drawer, _ = expect("Drawer", inputs["drawer"])
    seen = set()

    def keyboard_pid():
        decoder = ui["decoder"]
        return verify_ime(decoder["text_entries"](mem, b"ActivityManager"), record[0],
                          keyboard_history(mem, record[0]))

    conflict = None

    def open_keyboard(after=None):
        nonlocal conflict
        touch(176, 38, label="Focus")
        expect("Keyboard visible", lambda f, r: keyboard(f, r, ""))
        # The first fully drawn keyboard can still be in its opening transition.
        # Only send keys after a new acknowledgment for this show request.
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            rows = list(ui["decoder"]["text_entries"](mem, b"ImeTracker"))
            if after is not None:
                rows = [row for row in rows if row[2] > after]
            shown = ime_shown(rows)
            reissued = reissued_ime_shows(rows, record[0])
            shown.update(reissued.values())
            if shown - seen:
                if set(reissued.values()) - seen:
                    print("IME show confirmed on a replacement WindowManager token", flush=True)
                seen.update(shown)
                elapsed = time.monotonic() - origin
                print(f"IME show confirmed at {elapsed:.4f} s", flush=True)
                return elapsed
            if after is not None and os.getenv("J72T_VM_IME_DIAGNOSTIC") == "1":
                conflict = repeated_finish(rows, seen, record[0], after)
                if conflict:
                    print("DIAGNOSTIC conflicting keyboard completion", conflict, flush=True)
                    return None
            time.sleep(.05)
        raise TimeoutError("Android did not acknowledge the keyboard request")

    ready = open_keyboard()
    final_keys = CLOCK[:2] if prefix else CLOCK
    for name, keys, target in (("Search", CLOCK, "Clock"), ("Delete", [DELETE], "Cloc"),
                               ("Clear", [DELETE]*4, ""), ("Retype", final_keys, None)):
        for i, key in enumerate(keys):
            touch(*key, label=name)
            if name != "Retype" or i + 1 < len(keys):
                time.sleep(.14)
        if name == "Clear":
            expect("Empty drawer after clear", dismissed)
            ime = keyboard_pid()
            deadline = time.monotonic() + 4
            while True:
                history = list(ui["decoder"]["text_entries"](mem, b"ImeTracker"))
                if ime_hidden(history, seen, record[0], ime):
                    break
                if time.monotonic() >= deadline:
                    raise TimeoutError("No confirmed keyboard dismissal")
                time.sleep(.05)
            print(f"IME hide confirmed at {time.monotonic() - origin:.4f} s", flush=True)
            open_keyboard(max(row[2] for row in history))
        elif name == "Retype":
            expect("Prefix" if prefix else name, lambda f, r: clock_result(f, r, prefix))
        else:
            expect(name, lambda f, r: keyboard(f, r, target))
    # Tap once on the first matching frame. A fixed delay can mask a stale
    # clickable app grid under an already rendered result.
    tapped = time.monotonic()
    touch(68, 91, label="Clock")
    opened, _ = expect("Clock", inputs["clock"], 10)
    print(f"Tap to Clock {(opened - (tapped - origin))*1000:.1f} ms", flush=True)
    # The first taskbar tip may animate in after the app bar.
    time.sleep(1.1)
    sample = vk["sample"](window)
    if sample and tour["taskbar_tip"](sample[-1]):
        touch(261, 448, label="Done")
        time.sleep(.8)
    touch(302, 498, label="Home")
    expect("Return Home", vk["launcher_sample"])
    if ui["service_record"](mem) != record or not ui["launcher_focused"](mem, *record[:2]):
        raise ValueError("SystemUI changed or final focus lost")
    pid = keyboard_pid()
    clock = verify_clock(ui["decoder"]["text_entries"](mem, b"ActivityTaskManager"),
                         ui["focus_events"](mem, *record[:2]), *record[:2])
    print("Clock launch, display and input focus sequences", *clock)
    return pid, drawer, ready, conflict


def main():
    if len(sys.argv) != 2:
        raise SystemExit("Expected QEMU launch time in monotonic nanoseconds")
    work = Path.cwd()
    origin = int(sys.argv[1]) / 1e9
    if (work.parent != Path("/dev/shm") or not re.fullmatch("j72t-staged-[a-zA-Z0-9]{8}", work.name)
            or work.stat().st_uid != os.getuid() or work.stat().st_mode & 0o077
            or not 0 <= time.monotonic() - origin < 5
            or not all((work / flag).is_file() for flag in
                       ("adbe-preview", "h4-selftest", "input-enabled", "touch-enabled", "preview-enabled"))):
        raise ValueError("Expected freshly started, private H4 VM")
    for name in ("TABLET_STYLE", "LAUNCHER_CANVAS", "APP_CANVAS", "CLOCK_CANVAS", "BOUND_TABLET"):
        os.environ["J72T_VM_" + name] = "1"
    endpoint = work / "state.sock"
    while not endpoint.exists() and time.monotonic() - origin < 5:
        time.sleep(.02)
    if endpoint.is_symlink() or not endpoint.is_socket() or endpoint.stat().st_uid != os.getuid():
        raise ValueError("Unexpected input endpoint")
    with nav["guest_memory"](work) as mem, socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        sock.connect(str(endpoint))
        with sock.makefile("rwb", buffering=0) as stream, \
                memoryview(mem)[vk["OFFSET"]:vk["OFFSET"] + vk["SIZE"]] as window:
            output = os.getenv("J72T_VM_KEYBOARD_CAPTURE")
            prefix = os.getenv("J72T_VM_SEARCH_PREFIX") == "1"
            if output and prefix:
                raise ValueError("Keyboard recording requires the complete query")
            recording = Recording(window) if output else None
            try:
                pid, drawer, ready, conflict = exercise(stream, window, origin, mem, recording, prefix=prefix)
            finally:
                if recording:
                    recording.finish()
            tour["command"](stream, "quit")
            if recording:
                recording.save(Path(output))
            # Keep the complete interaction for diagnosis even on a slow boot.
            if drawer >= 30 or ready >= 30:
                raise ValueError("Drawer or keyboard took 30 seconds or longer")
            if conflict:
                print("DIAGNOSTIC retyped text, launched Clock and returned to focused Home")
                raise ValueError("Conflicting second IME completion despite functional input")
            print(f"PASS keyboard pid={pid}, search, deletion, retyping, app launch and return")


if __name__ == "__main__":
    main()
