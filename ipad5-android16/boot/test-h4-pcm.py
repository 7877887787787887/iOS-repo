"""Evidence checks for the H4 VM audio path."""
from pathlib import Path
import runpy
import unittest

pcm = runpy.run_path(str(Path(__file__).with_name("check-h4-pcm.py")))
prefix = b"\xff\xff?J72VM ALSA "
ready = prefix + b"stereo ready\0"
setup = [prefix + b"control=%d value=%d uid=1041 pid=690 end\0" % (i, int(i > 0)) for i in range(3)]
started = prefix + b"playback rate=48000 channels=2 uid=1041 pid=690 end\0"
app = (2000, 2049, 12000, 4, b"speaker frames=24000 rate=48000 channels=2")
service = (1000, 921, 11000, 3, b"audio")
closed = (1041, 690, 12100, 3, b"teardownIo: closing PCM devices")


class SilentPcm(unittest.TestCase):
    def test_mixer_evidence(self):
        route = pcm["route"]
        self.assertEqual(route(ready + b"".join(setup)), 690)
        for bad in (b"".join(setup), ready + b"".join(setup[::-1]), ready + setup[0] + setup[2],
                    ready + setup[0] + setup[1] + setup[2].replace(b"690", b"691"),
                    ready + b"".join(setup).replace(b"value=0", b"value=1"),
                    ready + b"".join(setup).replace(b"1041", b"1000")):
            with self.assertRaises(ValueError):
                route(bad)

    def test_soundpool_requires_the_same_process_and_a_successful_load(self):
        check = pcm["decoded"]
        tap = (2000, 2049, 12090, 4, b"SoundPool decoded Effect_Tick.ogg")
        service = (1013, 702, 8000, 4, b'Available Codec2 services: "software"')
        check([app], [tap, tap], [], [], [service])
        for bad in ([], [tap, (*tap[:2], 12100, *tap[3:])], [(1000, *tap[1:])],
                    [(2000, 199, *tap[2:])], [(*tap[:2], app[2], *tap[3:])],
                    [(*tap[:3], 6, tap[4])], [(*tap[:4], b"decoded")]):
            with self.assertRaises(ValueError):
                check([app], bad, [], [], [service])
        failed = (1000, 921, 8392, 5, b"Error while loading samples")
        no_codec = (*service[:4], b"No Codec2 services declared in the manifest.")
        for errors, sound, stores in (([], [], []), ([], [], [service, no_codec]),
                                      ([failed], [], [service]), ([], [failed], [service])):
            with self.assertRaises(ValueError):
                check([app], [tap], errors, sound, stores)

    def test_position_warning_and_close_order(self):
        check = pcm["verify"]
        for when in (10001, app[2]):
            with self.assertRaisesRegex(ValueError, "close after playback"):
                check(True, [app], [service], [(*closed[:2], when, *closed[3:])], 690, 921, 9900)
        warning = (1041, 690, 11999, 5, b"refinePosition: no opened devices")
        with self.assertRaisesRegex(ValueError, "position queried"):
            check(True, [app], [service], [warning, closed], 690, 921, 9900)

    def test_kernel_start(self):
        running = pcm["started"]
        self.assertFalse(running(ready, 690))
        self.assertTrue(running(started, 690))
        for bad in (started * 2, started.replace(b"48000", b"44100"),
                    started.replace(b"pid=690", b"pid=702"), started.replace(b"channels=2", b"channels=1")):
            with self.assertRaises(ValueError):
                running(bad, 690)

    def test_playback_requires_android_and_alsa(self):
        check = pcm["verify"]
        check(True, [app, app], [service], [closed], 690, 921, 9900)
        for playback, probe, events in (
                (False, [app], [service]), (True, [], [service]), (True, [app], []),
                (True, [(1000, *app[1:])], [service]),
                (True, [(*app[:2], 98, *app[3:])], [service]),
                (True, [(*app[:4], b"launch-failed")], [service]),
                (True, [app], [service, (1013, 699, 12394, 6, b"failed")])):
            with self.assertRaises(ValueError):
                check(playback, probe, events, [closed], 690, 921, 9900)
        for rows in ([], [(1041, 699, *closed[2:])], [closed, (1041, 690, 12089, 5,
                     b"transfer: sink 0 incomplete data sent, dropping 4096 frames")]):
            with self.assertRaises(ValueError):
                check(True, [app], [service], rows, 690, 921, 9900)


if __name__ == "__main__":
    unittest.main()
