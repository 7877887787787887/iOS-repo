"""Test a single touch on a disposable J72t QEMU guest. Default to inspection."""
import argparse
import json
import time


def request(stream, name, **args):
    stream.write(json.dumps({"execute": name, "arguments": args}).encode() + b"\n")
    stream.flush()
    while True:
        result = json.loads(stream.readline())
        if "event" in result:
            continue
        if "error" in result:
            raise RuntimeError(result["error"])
        return result["return"]


def point(x, y):
    if not 0 <= x < 1536 or not 0 <= y < 2048:
        raise ValueError("Expected a pixel on the 1536 by 2048 guest display")
    return [{"type": "abs", "data": {"axis": axis, "value": int((p + .5) * 32768 / size)}}
            for axis, p, size in (("x", x, 1536), ("y", y, 2048))]


def tap(send, x, y):
    def contact(down):
        return {"type": "btn", "data": {"button": "touch", "down": down}}
    position = point(x, y)
    send(position + [contact(True)])
    try:
        time.sleep(0.12)
    finally:
        send([contact(False)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tap", type=int, nargs=2, metavar=("X", "Y"))
    args = parser.parse_args()
    from guest import connect, private_monitor
    with private_monitor(), connect(qmp=True) as sock, sock.makefile("rwb") as stream:
        if "QMP" not in json.loads(stream.readline()):
            raise RuntimeError("Missing QMP greeting")
        request(stream, "qmp_capabilities")
        active = [m for m in request(stream, "query-mice") if m["current"]]
        if (len(active) != 1 or not active[0]["absolute"] or
                active[0]["name"] != "QEMU Virtio Tablet"):
            raise RuntimeError("Expected the QEMU Virtio Tablet")
        if not request(stream, "query-status")["running"]:
            raise RuntimeError("Guest is stopped")
        print("Guest running with an absolute VirtIO tablet")
        if args.tap:
            tap(lambda events: request(stream, "input-send-event", events=events), *args.tap)
            print("Touch submitted. Check the guest frame and activity log.")


if __name__ == "__main__":
    main()
