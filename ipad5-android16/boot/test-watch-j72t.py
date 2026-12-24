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
    props = ["j72t-port", "s8003", "36", "running", "running", "stopped", "1", "Enforcing", "871"]
    def fake(*args):
        if args == ("devices", "-l"):
            return f"other device usb:3-10 transport_id:3\ntrial {state} usb:3-1 transport_id:7\n"
        assert args[:3] == ("-t", "7", "shell") and state == "device"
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
    for index, value in [(6, "0"), (8, "absent"), (3, "restarting"), (4, "stopped")]:
        previous, props[index] = props[index], value
        expect("Android starting")
        props[index] = previous
    props[0] = "other"
    expect("Unconfirmed Android identity")
