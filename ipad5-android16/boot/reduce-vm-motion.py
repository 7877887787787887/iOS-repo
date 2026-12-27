"""Enable Remove animations from a freshly booted 768x1024 test VM's Settings."""
from pathlib import Path
import argparse
import hashlib
import runpy
import time

here = Path(__file__).parent
input_vm = runpy.run_path(str(here / "test-vm-input.py"))["send"]
snapshot = runpy.run_path(str(here / "read-vkms-preview.py"))["snapshot"]
measure = runpy.run_path(str(here / "measure-vm-tap.py"))["run"]
# Exact RGB matches to stable labels in the private English tablet layout.
# Each action requires its own confirmation, including the initial switch state.
regions = {
    "settings": (20, 65, 119, 32, "3f7a3e805036be64ab277225067f044c93564e56f64869ccd10fb469d6692c65"),
    "accessibility": (20, 442, 115, 26, "a69c0de624ad4a7c721f83924d1aab1c12f834dfea08749be1ac575c55ba45e4"),
    "color": (6, 155, 119, 31, "578fcda9d052dd8b94c60398d36654992ea96aa578ebb9fcc2ff4218e1143c77"),
    "off": (10, 248, 367, 32, "e0ded2b1c3aaa4bbd158c22653e3bc251243d1fae52b0fd1d4de6be7c7308ff5"),
    "on": (10, 248, 367, 32, "d1282ca5f2260b4f14cdb0f70cd27ef63b618271e225b29f3087c837611c8cf3"),
}


def matches(rgb, region):
    x, y, w, h, expected = regions[region]
    area = b"".join(rgb[(r * 384 + x) * 3:(r * 384 + x + w) * 3] for r in range(y, y+h))
    return hashlib.sha256(area).hexdigest() == expected


def wait(guest, *states):
    until = time.monotonic() + 12
    while time.monotonic() < until:
        rgb = snapshot(guest)[-1]
        for state in states:
            if matches(rgb, state):
                return state
        time.sleep(.12)
    raise RuntimeError("VM screen mismatch, leaving controls untouched at " + " or ".join(states))


def tune(guest):
    input_vm(guest, None)
    if wait(guest, "settings", "accessibility") == "settings":
        measure(guest, 180, 391, 150, 2.3, 132)
    wait(guest, "accessibility")
    input_vm(guest, (50, 458))
    wait(guest, "color")
    input_vm(guest, (69, 172))
    if wait(guest, "on", "off") == "off":
        input_vm(guest, (359, 264))
    wait(guest, "on")
    print("PASS Remove animations confirmed on the Android settings page")
    input_vm(guest, (302, 498))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("guest", type=Path)
    tune(p.parse_args().guest)
