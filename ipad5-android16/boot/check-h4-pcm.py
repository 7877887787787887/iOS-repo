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


def verify(playback, probe, system, alsa, audio_pid, server, after):
    if not playback:
        raise ValueError("Missing kernel PCM start")
    events = set(probe)
    if len(events) != 1:
        raise ValueError("Missing or conflicting AudioTrack proof")
    uid, pid, seq, level, msg = events.pop()
    if (uid != 2000 or pid == server or seq <= after or level != 4 or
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
            raise ValueError("ALSA transfer warning or error")
        if (uid == 1041 and pid == audio_pid and seq > after and
                msg == b"teardownIo: closing PCM devices"):
            active = True
    if not active:
        raise ValueError("Missing ALSA worker close")
