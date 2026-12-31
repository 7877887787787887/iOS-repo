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
