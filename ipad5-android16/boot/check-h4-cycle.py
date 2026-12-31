"""Check a real Android screen-off and wake on the disposable QEMU GPIO button."""
import re
import subprocess
import time

TRANSITION = re.compile(rb"\xff\xff\?J72VM DWI (blank|restore) ms=(\d{1,6}) uid=(\d+) pid=(\d+) level=(\d+) end")
SAVED = re.compile(rb"\xff\xff\?J72VM DWI slot=3 sec=\d+ uid=1000 pid=(\d+) level=(\d+) end")


def state(kernel):
    saved = SAVED.findall(kernel)
    if len(saved) != 1:
        raise ValueError("Missing initial Lights HAL write")
    pid, original = map(int, saved[0])
    if not (1 < pid < 4194304 and 0 < original <= 1973):
        raise ValueError("Invalid Lights HAL writer or level")
    writes = TRANSITION.findall(kernel)
    if len(writes) > 2:
        raise ValueError("Extra display transitions")
    stamps = []
    for i, (event, ms, uid, writer, level) in enumerate(writes):
        if (event != (b"blank", b"restore")[i] or uid != b"1000" or int(writer) != pid
                or int(level) != (0, original)[i] or int(ms) < 140000):
            raise ValueError("Unexpected Lights HAL transition")
        stamps.append(int(ms))
    if len(stamps) == 2 and stamps[1] - stamps[0] < 2000:
        raise ValueError("Wake before the second pulse")
    return stamps


def suspend_evidence(kernel):
    # printk may wrap while the screen is off. Start at the blanking callback.
    events = (b"\xff\xff?J72VM DWI blank ms=", b"\xff\xff?PM: suspend entry (s2idle)",
              b"\xff\xff?PM: suspend exit", b"\xff\xff?J72VM DWI restore ms=")
    if any(kernel.count(marker) != 1 for marker in events):
        raise ValueError("Missing or ambiguous suspend-to-idle evidence")
    start = kernel.index(events[0])
    positions = [(kernel.index(marker) - start) % len(kernel) for marker in events]
    if positions != sorted(positions):
        raise ValueError("Suspend outside the display cycle")


def clocks(kernel, off_ms):
    rows = re.findall(rb"\xff\xff\?J72VM DWI clocks elapsed=(\d{1,6}) active=(\d{1,6}) end", kernel)
    if len(rows) != 1:
        raise ValueError("Missing or duplicate kernel screen cycle clocks")
    elapsed, active = map(int, rows[0])
    if abs(elapsed - off_ms) > 5 or active < 300 or elapsed - active < 1000:
        raise ValueError("Unexpected elapsed or active time across screen cycle")
    return active


def check_startup_power(entries, timings, server):
    # Check retained logd records. A missing boundary is an incomplete run.
    phases = set()
    for uid, pid, seq, _, msg in timings:
        if uid != 1000 or pid != server:
            continue
        if msg == b"StartAudioService":
            phases.add((seq, "start"))
        elif re.fullmatch(rb"StartAudioService took to complete: [0-9]+ms", msg):
            phases.add((seq, "end"))
        elif msg == b"OnBootPhase_500_com.android.server.power.PowerManagerService":
            phases.add((seq, "ready"))
    if ([name for _, name in sorted(phases)] != ["start", "end", "ready"]
            or len({seq for seq, _ in phases}) != 3):
        raise ValueError("Incomplete AudioService startup timing")
    for uid, pid, _, priority, msg in entries:
        if (uid == 1000 and pid == server and priority >= 5
                and msg.startswith(b"Tried to acquire wake lock for invalid display:")):
            raise ValueError("Invalid display wake lock")


def wait_for_audit(read_entries, server, after, *, sf_pid=None):
    # QMP quit freezes guest RAM. Finish the logcat check while logd can
    # still write its result, after the last timed gesture.
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        rows = list(read_entries())
        if rows:
            return sleep_audit(rows, server, after, sf_pid=sf_pid)
        time.sleep(.2)
    raise ValueError("Android sleep audit timed out before VM exit")


def sleep_audit(entries, server, after, *, sf_pid=None):
    rows = set(entries)
    if len(rows) != 1:
        raise ValueError(f"Expected one Android sleep audit, observed {len(rows)}")
    uid, pid, seq, level, body = rows.pop()
    if body in (b"error pidof", b"error logcat", b"error classify", b"error surfaceflinger", b"error getprop"):
        raise ValueError("Android sleep audit failed at " + body.split()[1].decode())
    match = re.fullmatch(rb"([1-9]\d{0,6}) (\d{3}\.\d{2}) (none|conflict|[SW]{1,2}) ([1-9]\d{0,6}) running", body)
    if (not match or uid != 2000 or not 1 < pid < 4194304 or level != 4
            or not after < seq < 1 << 48 or int(match[1]) != server or not 162 <= float(match[2]) < 185):
        raise ValueError("Invalid Android sleep audit")
    compositor = int(match[4])
    if (not 1 < compositor < 4194304 or compositor in (pid, server)
            or (sf_pid is not None and compositor != sf_pid)):
        raise ValueError("Unexpected SurfaceFlinger PID after wake")
    if match[3] != b"SW":
        raise ValueError("Android system log power transitions " + match[3].decode())
    return seq


def transitions(entries, server, after):
    events = set()
    for uid, pid, seq, priority, msg in entries:
        if uid != 1000 or pid != server or seq <= after or priority != 4:
            continue
        if msg.startswith(b"Going to sleep due to "):
            events.add((seq, "off" if msg.startswith(b"Going to sleep due to power_button ") else "other"))
        if msg.startswith(b"Waking up from "):
            button = msg.startswith(b"Waking up from Asleep ") and b", reason=WAKE_REASON_POWER_BUTTON," in msg
            events.add((seq, "on" if button else "other"))
    return sorted(events)


def framework(entries, server, after):
    rows = transitions(entries, server, after)
    if [name for _, name in rows] != ["off", "on"] or rows[0][0] >= rows[1][0]:
        raise ValueError(f"Missing or conflicting Android power-button transitions {rows}")


def check_button(work):
    def get(*args):
        return subprocess.check_output(["fdtget", *args[:2], work / "virt.dtb", *args[2:]],
                                       text=True, timeout=2).strip()
    if (get("-t", "s", "/", "compatible").split() !=
            ["apple,j72t", "apple,s8003", "apple,arm-platform", "linux,dummy-virt"]
            or get("-t", "i", "/gpio-keys/poweroff", "linux,code") != "116"
            or get("-t", "s", "/gpio-keys/poweroff", "label") != "VM Display Cycle"
            or get("-t", "i", "/", "j72t-vm-display-cycle") != ""):
        raise ValueError("Expected the isolated virtual power button")


def cycle(work, stream, command, ring, snapshot, expect, home, drawer, measure, matches, origin, *,
          checkpoint=None):
    check_button(work)
    if state(ring()):
        raise ValueError("Screen changed before pulse")
    def pulse():
        if not command(stream, "query-status")["running"]:
            raise ValueError("Guest no longer running")
        # QEMU virt pulses GPIO 3. The caller owns this private guest's state.sock.
        start = time.monotonic()
        command(stream, "system_powerdown")
        return start

    def wait_level(start, count):
        while time.monotonic() - start < 8:
            stamps = state(ring())
            if len(stamps) == count:
                return stamps, round((time.monotonic() - start) * 1000, 1)
            time.sleep(.025)
        raise ValueError("No virtual backlight transition after pulse " + str(count))

    off = pulse()
    first, blank = wait_level(off, 1)
    print("VM display blank observed", flush=True)
    wake_at = time.monotonic() + 2.5
    if checkpoint:
        checkpoint(blank=True)
    time.sleep(max(0, wake_at - time.monotonic()))
    if state(ring()) != first:
        raise ValueError("Backlight returned before wake button")
    previous = snapshot(work)[0]
    wake = pulse()
    stamps, light = wait_level(wake, 2)
    print("VM display brightness restored", flush=True)
    seq = expect("wakeHome", home, previous, restore_ms=stamps[1])
    visible = round((time.monotonic() - wake) * 1000, 1)
    result = dict(blank_ms=blank, off_interval_ms=stamps[1]-stamps[0],
                  restore_ms=light, home_ms=visible)
    kernel = ring()
    suspend_evidence(kernel)
    result["active_ms"] = clocks(kernel, result["off_interval_ms"])
    result["suspend_ms"] = result["off_interval_ms"] - result["active_ms"]
    if checkpoint:
        checkpoint(power=True)
    time.sleep(.5)
    for name, args, match in (("wakeDrawer", (184, 392, 150, 4, 115), drawer),
                              ("wakeReturn", (302, 498, 65, 5, None), home)):
        data = measure(work, *args, match=matches[match], origin=origin)
        if data["match_ms"] is None:
            raise ValueError("Missing timed " + name)
        seq = expect(name, match, seq)
        result[name + "_ms"] = data["match_ms"]
    return result
