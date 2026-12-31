"""Correlate H4's silent ALSA device, AIDL speaker route and Android playback."""
import re

PREFIX = rb"\xff\xff\?J72VM ALSA "
CONTROL = re.compile(PREFIX + rb"control=(\d+) value=(\d+) uid=(\d+) pid=(\d+) end")
PLAY = re.compile(PREFIX + rb"playback rate=(\d+) channels=(\d+) uid=(\d+) pid=(\d+) end")


def route(kernel):
    ready = kernel.find(b"\xff\xff?J72VM ALSA stereo ready")
    rows = list(CONTROL.finditer(kernel))
    if ready < 0 or len(rows) < 3 or rows[0].start() <= ready:
        raise ValueError("Missing ALSA mixer setup")
    first = [tuple(map(int, m.groups())) for m in rows[:3]]
    pid = first[0][-1]
    if (not 1 < pid < 4194304 or first != [
            (0, 0, 1041, pid), (1, 1, 1041, pid), (2, 1, 1041, pid)]):
        raise ValueError("Invalid Android speaker route")
    return pid


def started(kernel, pid):
    rows = [tuple(map(int, row)) for row in PLAY.findall(kernel)]
    if not rows:
        return False
    if rows != [(48000, 2, 1041, pid)]:
        raise ValueError("Unexpected ALSA playback process or format")
    return True


def decoded(probe, tap, effects, sound, codecs):
    """Require a positive callback from the same post-playback probe."""
    first, second = set(probe), set(tap)
    if len(first) != 1 or len(second) != 1:
        raise ValueError("Missing or conflicting tap decode")
    uid, pid, seq, level, message = second.pop()
    speaker = first.pop()
    if ((uid, pid) != speaker[:2] or uid != 2000 or seq <= speaker[2] or level != 4
            or message != b"SoundPool decoded Effect_Tick.ogg"):
        raise ValueError("Unrelated SoundPool result")
    for rows in (effects, sound):
        if any(row[3] >= 5 for row in rows):
            raise ValueError("Sound effect load warning or error")
    stores = {msg for _, _, _, _, msg in codecs if b"Codec2 services" in msg}
    if stores != {b'Available Codec2 services: "software"'}:
        raise ValueError("Missing or conflicting software codec service")


def picture_profile(probe, tap, codecs, media):
    # Check the positive decoder evidence between the verified playback
    # and the successful callback in the same probe process.
    first, second = set(probe), set(tap)
    if len(first) != 1 or len(second) != 1:
        raise ValueError("Missing or conflicting profile boundaries")
    start, end = first.pop(), second.pop()
    if (start[:2] != end[:2] or start[0] != 2000 or not start[2] < end[2]
            or start[3:] != (4, b"speaker frames=24000 rate=48000 channels=2")
            or end[3:] != (4, b"SoundPool decoded Effect_Tick.ogg")):
        raise ValueError("Unexpected profile probe")
    # Video still uses the default profile. Attribute its warning only with
    # an unambiguous HEVC configuration in another process. Fail closed on
    # incomplete log retention, concurrent configurations or probe errors.
    codecs = set(codecs)
    video = 0
    hevc = b"Created component [c2.android.hevc.decoder] for [c2.android.hevc.decoder]"
    ready = b"[c2.android.hevc.decoder] buffers are bound to CCodec for this session"
    for uid, pid, seq, level, message in set(media):
        if level < 5 or b"Media Quality Service not found" not in message:
            continue
        history = sorted((n, p, m) for u, i, n, p, m in codecs
                         if (u, i) == (uid, pid) and n < seq and
                         (m.startswith(b"Created component") or b"buffers are bound" in m))
        if (pid == start[1] or not history or history[-1][1:] != (4, hevc)
                or (uid, pid, seq + 1, 3, ready) not in codecs):
            raise ValueError("Retained picture service lookup error")
        video += 1
    created = b"Created component [c2.android.vorbis.decoder] for [c2.android.vorbis.decoder]"
    bound = b"[c2.android.vorbis.decoder] buffers are bound to CCodec for this session"
    rows = sorted({(seq, level, msg) for uid, pid, seq, level, msg in codecs
                   if (uid, pid) == start[:2] and start[2] < seq < end[2] and msg in (created, bound)})
    if [row[1:] for row in rows] != [(4, created), (3, bound)] or rows[0][0] >= rows[1][0]:
        raise ValueError("Missing Vorbis decoder configuration")
    return video


def capability_check(probe, tap, decisions, faults, resources):
    # picture_profile has already checked both boundaries and decoder order.
    start, = set(probe)
    finish, = set(tap)
    rows = set(decisions)
    relevant = {row for row in rows if row[:2] == start[:2] and start[2] < row[2] < finish[2]}
    if not relevant or not rows:
        raise ValueError("Missing capability evidence")
    result = {"usage": 0, "resources": 0}
    for row in rows:
        match = re.fullmatch(rb"\[c2\.android\.vorbis\.decoder#\d{1,3}\] absent index="
                             rb"(0x5200081c|0x60010821) descriptors=([1-9]\d{0,3})", row[4])
        if not match or row[3] != 3 or int(match[2]) > 4096:
            raise ValueError("Unexpected capability evidence")
        field = "usage" if match[1] == b"0x5200081c" else "resources"
        result[field] += 1
    if (sum(b"index=0x5200081c " in row[4] for row in relevant) != 1
            or not result["resources"]):
        raise ValueError("Missing Vorbis tuning decision")
    if any(row[3] >= 6 for row in faults):
        raise ValueError("Retained component interface error")
    if any(row[3] >= 6 and b"required system resources" in row[4] for row in resources):
        raise ValueError("Retained component resource error")
    return result


def verify(playback, probe, system, alsa, audio_pid, server, after):
    if not playback:
        raise ValueError("Missing kernel PCM start")
    events = set(probe)
    if len(events) != 1:
        raise ValueError("Missing or conflicting AudioTrack proof")
    uid, pid, completed, level, msg = events.pop()
    if (uid != 2000 or pid == server or completed <= after or level != 4 or
            msg != b"speaker frames=24000 rate=48000 channels=2"):
        raise ValueError("Invalid AudioTrack proof")
    found = False
    for uid, pid, seq, level, msg in system:
        if level >= 6:
            raise ValueError("Retained AudioSystem error")
        if uid == 1000 and pid == server:
            found = True
    if not found:
        raise ValueError("Missing system server AudioSystem evidence")
    active = False
    for uid, pid, seq, level, msg in alsa:
        if level >= 5:
            if msg == b"refinePosition: no opened devices":
                raise ValueError("ALSA position queried without open devices")
            raise ValueError("ALSA warning or error")
        if (uid == 1041 and pid == audio_pid and seq > completed and
                msg == b"teardownIo: closing PCM devices"):
            active = True
    if not active:
        raise ValueError("Missing ALSA worker close after playback")
