#!/usr/bin/env python3
import io
import os
import runpy
import stat
from contextlib import redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

tool = runpy.run_path(str(Path(__file__).with_name("watch-j72t.py")))
probe = tool["probe"]
EarlyReader = tool["EarlyReader"]
report = tool["RecoveryWatch"]()
assert not list(report.update("Omarchy", []))
assert list(report.update("Early USB connected", ["failed-attach-data"] * 3)) == [
    "Android stopped during attach-data"]
assert "requested" in next(report.update(None, ["return-orchard"]))
assert not list(report.update("USB absent", []))
assert not list(report.update("DFU", []))
assert "Verify Linux over SSH" in next(report.update("Omarchy", []))
assert not list(report.update("Omarchy", []))
assert "Manual recovery" in next(report.update(None, ["recovery-unavailable"]))
assert not list(report.update(None, ["recovery-unavailable"]))
assert not list(report.update(None, ["recovery-check"]))
assert not list(report.update("Omarchy", []))
print("PASS recovery reports distinguish failure, USB return request and Linux enumeration")
with TemporaryDirectory() as temp:
    root = Path(temp)
    node = root / "3-1"
    node.mkdir()
    def usb(vid, pid, product):
        (node / "devnum").write_text("10\n")
        for key, val in zip(("idVendor", "idProduct", "product"), (vid, pid, product)):
            (node / key).write_text(val)

    state = "unauthorized"
    props = ["j72t-port", "s8003", "36", "running", "running", "stopped", "1", "Enforcing", "871", "955"]
    home = ("  Display: mDisplayId=0 (organized)\n"
            "  mCurrentFocus=Window{abcd u0 com.android.launcher3/"
            "com.android.launcher3.uioverrides.QuickstepLauncher}\n"
            "  mTopFocusedDisplayId=0\n")
    focus = home
    def fake(*args):
        if args == ("devices", "-l"):
            return f"other device usb:3-10 transport_id:3\ntrial {state} usb:3-1 transport_id:7\n"
        assert args[:3] == ("-t", "7", "shell") and state == "device"
        if args[3].startswith("dumpsys window |"):
            if focus is None:
                raise OSError("USB disappeared")
            return focus
        assert "pidof com.android.launcher3" in args[3]
        return "\n".join(props) + "\n"

    def expect(prefix):
        result = probe("3-1", root, fake)
        assert result.startswith(prefix), result
        print("PASS", prefix)

    expect("USB absent")
    usb("05ac", "1014", "Omarchy")
    expect("Omarchy")
    usb("05ac", "1227", "")
    expect("DFU")
    for name in ("m1n1 uartproxy", "m1n1 uartproxy j72t-b36a3d69"):
        usb("1209", "316d", name)
        expect("m1n1 USB proxy descriptor (board unverified)")
    usb("1209", "316d", "another device")
    expect("Other USB device")
    usb("05ac", "1014", "m1n1 uartproxy")
    expect("Apple USB")
    usb("18d1", "4ee7", "Other")
    expect("Other USB device")
    usb("18d1", "4ee7", "iPad 5 Android")
    expect("Android ADB unauthorized")
    no_serial = lambda *args: "(no serial number) device usb:3-1 transport_id:7" if args[0] == "devices" else (
        "j72t-port\ns8003\n36\nrestarting\nrestarting\n\n\nEnforcing\nabsent\nabsent\n")
    assert "surfaceflinger=restarting" in probe("3-1", root, no_serial)
    state = "device"
    expect("Android Launcher3 focused")
    focus = home.replace("mCurrentFocus=Window", "mCurrentFocus=null ")
    expect("Android framework up, home unconfirmed")
    for focus, expected in [
        (home, "yes"), (home.replace("mTopFocusedDisplayId=0", "mTopFocusedDisplayId=1"), "no"),
        (home.replace("QuickstepLauncher", "OtherActivity"), "no"),
        (home.replace("QuickstepLauncher}", "QuickstepLauncher EXITING}"), "no"),
        (home.replace("mDisplayId=0", "mDisplayId=1"), "unknown"),
        (home.replace("com.android.launcher3/", "com.android.launcher3.fake/"), "no"),
        (home + home, "unknown"), (home + "Display: mDisplayId=0\n", "unknown"),
        ("", "unknown"), (None, "unknown"),
    ]:
        result = probe("3-1", root, fake)
        assert result.endswith("HomeFocused=" + expected), result
        assert "QuickstepLauncher" not in result
    focus = home
    def change_during_dump(*args):
        answer = fake(*args)
        if args[-1].startswith("dumpsys window |"):
            (node / "devnum").write_text("11\n")
        return answer

    def disconnect_during_dump(*args):
        if args[-1].startswith("dumpsys window |"):
            (node / "idProduct").unlink()
            raise OSError("USB disappeared")
        return fake(*args)

    def adb_down(*args):
        raise OSError("ADB unavailable")

    assert probe("3-1", root, change_during_dump) == "USB changed during Android probe"
    assert probe("3-1", root, disconnect_during_dump) == "USB absent"
    usb("05ac", "1014", "Omarchy")
    expect("Omarchy")
    usb("18d1", "4ee7", "iPad 5 Android")
    assert probe("3-1", root, adb_down).startswith("Android USB present, ADB unavailable")
    print("PASS Android re-enumeration, disconnect during focus query and unavailable ADB")
    props[9] = "absent"
    assert probe("3-1", root, fake).endswith("Launcher3=False HomeFocused=unknown")
    props[9] = "955"
    for index, value in [(6, "0"), (8, "absent"), (3, "restarting"), (4, "stopped"), (5, "running")]:
        previous, props[index] = props[index], value
        expect("Android starting")
        props[index] = previous
    props[0] = "other"
    expect("Unconfirmed Android identity")

    reader = EarlyReader()
    assert reader.feed(b"J72T first-st") == []
    assert reader.feed(b"age-init\r\nJ72T nvme\n") == ["first-stage-init", "nvme"]
    assert reader.feed(b"J72T " + b"a" * 40 + b"\r\n") == ["a" * 40]
    assert reader.feed(b"bad\nJ72T UPPER\nJ72T foo2\nJ72T \nJ72T xx\x1b[31m\nJ72T \xff\n") == []
    assert reader.feed(b"J72T " + b"a" * 8000) == [] and len(reader.pending) <= 47
    assert reader.feed(b"J72T tail\nJ72T good\n") == ["good"]
    print("PASS framed markers, CRLF, invalid bytes and oversized input")

    def identity():
        return tool["usb_identity"](node)

    for bad in (("1d6b", "0104", "other"), ("18d1", "0104", "J72t boot diagnostics"),
                ("1d6b", "0105", "J72t boot diagnostics"), ("1d6b", "0104", "J72t boot diagnostics ")):
        usb(*bad)
        with patch.dict(probe.__globals__, diagnostic_tty=Mock(side_effect=AssertionError)):
            assert reader.poll(node, identity()) == (None, [])
    usb(*tool["EARLY_USB"])
    expect("Other USB device")  # no ACM read unless explicitly enabled
    assert reader.poll(node, identity()) == ("Early USB waiting for ACM", [])
    tty = (root / "ttyACM0", 123, 456)
    fake_os = Mock()
    fake_os.read.side_effect = [b"J72T first-", BlockingIOError(), b"stage\nJ72T second\n", b""]
    def attach(target):
        assert target == tty
        reader.fd = 1234
    with patch.dict(probe.__globals__, os=fake_os, diagnostic_tty=lambda *args: tty), \
            patch.object(reader, "attach", side_effect=attach) as attached:
        assert reader.poll(node, identity()) == ("Early USB connected", [])
        assert reader.poll(node, identity()) == ("Early USB connected", [])
        (node / "devnum").write_text("14")
        assert reader.poll(node, identity()) == ("Early USB connected", ["second"])
        assert attached.call_count == 2
        assert reader.poll(node, identity()) == ("Early USB changed", [])
        assert reader.fd is None
        def unplug(*args):
            usb("05ac", "1014", "Omarchy")
            return b"J72T stale\n"
        fake_os.read.side_effect = unplug
        assert reader.poll(node, identity()) == ("Early USB changed", [])
        assert reader.fd is None and fake_os.close.call_count == 3
        fake_os.write.assert_not_called()
    print("PASS strict gadget identity, reconnect, nonblocking read, hangup and stale data")

    usb(*tool["EARLY_USB"])
    if os.name == "posix":
        import termios
        tty_path = node / "3-1:1.0" / "tty" / "ttyACM0"
        tty_path.mkdir(parents=True)
        (tty_path / "dev").write_text("166:0\n")
        tty[0].touch()
        assert tool["diagnostic_tty"](node, root) is None  # regular file
        info = SimpleNamespace(st_mode=stat.S_IFCHR, st_rdev=os.makedev(166, 0), st_ino=123)
        with patch.object(Path, "lstat", return_value=info):
            target = tool["diagnostic_tty"](node, root)
            assert target == (tty[0], info.st_rdev, info.st_ino)
            (tty_path / "dev").write_text("166:1")
            assert tool["diagnostic_tty"](node, root) is None
            (tty_path.parent / "ttyACM1").mkdir()
            assert tool["diagnostic_tty"](node, root) is None
        with patch.object(os, "open", return_value=1234) as op, patch.object(os, "close"), \
                patch.object(os, "fstat", return_value=info), patch.object(termios, "tcsetattr") as settings, \
                patch.object(termios, "tcgetattr", return_value=[1, 2, 3, 4, 5, 6, []]):
            reader.attach(target)
            flags = op.call_args.args[1]
            assert flags & os.O_ACCMODE == os.O_RDONLY
            assert all(flags & f for f in (os.O_NONBLOCK, os.O_NOCTTY, os.O_NOFOLLOW))
            reader.close()
            assert settings.call_args.args[2][3] == 4
        print("PASS simulated Linux ACM sysfs selection and read-only flags")

    fake_clock = Mock()
    fake_clock.monotonic.side_effect = lambda: fake_clock.sleep.call_count * 0.2
    fake_clock.strftime.return_value = "timestamp"
    def next_stage(delay):
        assert delay == 0.2
        if fake_clock.sleep.call_count == 1:
            usb("05ac", "1014", "Omarchy")
    fake_clock.sleep.side_effect = next_stage
    with patch.dict(probe.__globals__, time=fake_clock), redirect_stdout(io.StringIO()) as output:
        tool["watch"]("3-1", 0.4, True, root)
    assert output.getvalue().splitlines() == ["timestamp Early USB waiting for ACM", "timestamp Omarchy"]
    print("PASS early polling and immediate resumption of normal USB monitoring")
