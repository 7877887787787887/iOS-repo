#!/usr/bin/env python3
import runpy
from pathlib import Path
from tempfile import TemporaryDirectory

probe = runpy.run_path(str(Path(__file__).with_name("watch-j72t.py")))["probe"]
with TemporaryDirectory() as temp:
    root = Path(temp)
    node = root / "3-1"
    node.mkdir()
    def usb(vid, pid, product):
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
    usb("18d1", "4ee7", "Other")
    expect("Other USB device")
    usb("18d1", "4ee7", "iPad 5 Android")
    expect("Android ADB unauthorized")
    state = "device"
    expect("Android boot completed")
    for focus, expected in [
        (home, "yes"), (home.replace("mTopFocusedDisplayId=0", "mTopFocusedDisplayId=1"), "no"),
        (home.replace("QuickstepLauncher", "OtherActivity"), "no"),
        (home.replace("QuickstepLauncher}", "QuickstepLauncher EXITING}"), "no"),
        (home.replace("mDisplayId=0", "mDisplayId=1"), "unknown"),
        (home.replace("com.android.launcher3/", "com.android.launcher3.fake/"), "no"),
        (home + home, "unknown"), ("", "unknown"), (None, "unknown"),
    ]:
        result = probe("3-1", root, fake)
        assert result.endswith("HomeFocused=" + expected), result
        assert "QuickstepLauncher" not in result
    focus = home
    props[9] = "absent"
    assert probe("3-1", root, fake).endswith("Launcher3=False HomeFocused=unknown")
    props[9] = "955"
    for index, value in [(6, "0"), (8, "absent"), (3, "restarting"), (4, "stopped"), (5, "running")]:
        previous, props[index] = props[index], value
        expect("Android starting")
        props[index] = previous
    props[0] = "other"
    expect("Unconfirmed Android identity")
