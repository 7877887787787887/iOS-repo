"""Pi only. Select the verified J72t trial once, then use Orchard's default."""
from pathlib import Path
import os
import sys
import time

ENTRY = "dev-j72t-android-91d64777"
BIN = "/home/pi/.local/bin/orchard"


def choose(root, now):
    token = root / "pending"
    try:
        # Claim before returning arguments. A crash cannot request a second Android boot.
        token.rename(root / "consumed")
    except FileNotFoundError:
        return []
    text = (root / "consumed").read_text()
    if not text.isdecimal() or not 0 < int(text) - now <= 600:
        return []
    return ["--device", "j72t", "--no-kloader", "--entry", ENTRY]


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] != "3-1":
        raise SystemExit("Expected the iPad on USB 3-1")
    state = Path(__file__).resolve().parent / "state"
    args = choose(state, time.monotonic())
    print("One-time J72t USB service trial" if args else "Orchard default", flush=True)
    os.execv(BIN, [BIN, "launch", *args])
