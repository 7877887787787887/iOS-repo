"""Read display and app timing on the physical J72t Android guest via an existing ADB connection."""
import argparse
import math
import re
from statistics import median
import subprocess

# Keep raw contacts and other input devices off the host. Never change display modes,
# reset frame history, inject a tap, or restart a service on the iPad.
IDENTITY = r"""
set -eu
[ "$(getprop ro.hardware)" = j72t ]
[ "$(getprop ro.product.device)" = j72t-port ]
[ "$(getprop ro.board.platform)" = s8003 ]
[ "$(getprop ro.build.version.sdk)" = 36 ]
[ "$(getprop sys.boot_completed)" = 1 ]
[ "$(wm size | head -n 1)" = "Physical size: 1536x2048" ]
event=
for f in /sys/class/input/event*/device; do
    [ -r "$f/name" ] || continue
    [ "$(cat "$f/name")" = "iPad6,11 Touchscreen" ] || continue
    case "$(readlink -f "$f")" in
        /sys/devices/platform/soc/20a08c000.spi/spi_master/spi*/spi*.*/input/input*) ;;
        *) exit 2 ;;
    esac
    [ -z "$event" ]
    event="/dev/input/$(basename "$(dirname "$f")")"
done
[ -c "$event" ]
echo J72t
dumpsys SurfaceFlinger --latency | head -n 1
"""
TOUCH = r"""
[ -r "$event" ]
timeout 12 getevent -qt "$event" | awk '
    $0 ~ /^\[ *[0-9]+\.[0-9]+\] / {
        stamp=$0
        sub(/^\[ */, "", stamp)
        sub(/\].*$/, "", stamp)
        code=$(NF-2) "/" $(NF-1)
        if (code == "0000/0003") { print "dropped"; exit 1 }
        if (code == "0003/0035" || code == "0003/0036") moved=1
        if (code == "0000/0000") {
            if (moved) print "move", stamp
            moved=0
        }
    }
'
"""
APPS = ("com.android.launcher3", "com.android.settings", "com.android.documentsui")
GFX = "".join(f"echo app {app}\ndumpsys gfxinfo {app} framestats | "
              r"""awk '/^---PROFILEDATA---$/ {inside=!inside; print; next} inside {print}'"""
              "\n" for app in APPS)


def period(line):
    if not re.fullmatch(r"[0-9]+", line) or not 16650000 <= int(line) < 16670000:
        raise ValueError("Expected the J72t 60 Hz scheduler period")
    return int(line)


def motion(lines):
    # Keep gaps between gestures separate. Intervals between moving reports
    # are not the controller's internal sample rate or touch-to-pixel latency.
    deltas = []
    previous = None
    idle = 0
    for line in lines:
        stamp = re.fullmatch(r"move (\d+)\.(\d{6})", line)
        if not stamp:
            raise ValueError("Invalid or dropped input sample")
        now = int(stamp[1]) * 1000000 + int(stamp[2])
        if previous is not None:
            gap = now - previous
            if gap <= 0:
                raise ValueError("Non-increasing input timestamps")
            if gap > 100000:
                idle += 1
            else:
                deltas.append(gap / 1000)
        previous = now
    if len(deltas) < 20:
        raise ValueError("Insufficient moving reports. Use a sustained swipe during the 12 s capture.")
    return deltas, idle


def frames(lines):
    """Read API 36 HWUI frame history by column name. Do not count incomplete frames."""
    inside = False
    results, skipped = [], 0
    for line in lines:
        if line == "---PROFILEDATA---":
            inside = not inside
            if inside:
                fields = None
            elif fields is None:
                raise ValueError("Missing frame header")
            continue
        if not inside:
            raise ValueError("Unexpected frame output")
        parts = line.rstrip(",").split(",")
        if fields is None:
            fields = parts
            if (len(set(fields)) != len(fields)
                    or not {"Flags", "IntendedVsync", "FrameCompleted"} <= set(fields)):
                raise ValueError("Unrecognized frame header")
            continue
        row = dict(zip(fields, map(int, parts), strict=True))
        start, end = row["IntendedVsync"], row["FrameCompleted"]
        if row["Flags"] != 0 or not 0 < start < end < (1 << 63) - 1:
            skipped += 1
            continue
        results.append((end - start) / 1e6)
    if inside:
        raise ValueError("Incomplete frame history")
    return results, skipped


def stats(samples):
    p95 = sorted(samples)[math.ceil(len(samples) * .95) - 1]
    return f"{len(samples)} samples, median {median(samples):.2f} ms, p95 {p95:.2f} ms"


def report(raw, touch):
    lines = raw.splitlines()
    if len(lines) < 2 or lines[0] != "J72t":
        raise ValueError("Expected the physical J72t with Apple SPI touch and a portrait Android display")
    interval = period(lines[1])
    print(f"SurfaceFlinger period {interval} ns ({1e9 / interval:.3f} Hz)")
    start = 2
    if touch:
        gaps, idle = motion(lines[start:lines.index("app " + APPS[0])])
        print(f"Moving report gaps {stats(gaps)}, {idle} gaps over 100 ms excluded")
        start = lines.index("app " + APPS[0])
    indexes = [i for i in range(start, len(lines)) if lines[i].startswith("app ")]
    if [lines[i] for i in indexes] != ["app " + app for app in APPS] or indexes[0] != start:
        raise ValueError("Missing or unexpected app section")
    incomplete = False
    for app, a, b in zip(APPS, indexes, indexes[1:] + [len(lines)], strict=True):
        data, skipped = frames(lines[a + 1:b])
        if len(data) < 20:
            print(app, "insufficient frame history", len(data), "usable,", skipped, "excluded")
            incomplete = True
            continue
        over = sum(1 for ms in data if ms > interval / 1e6)
        print(app, "HWUI intended vsync to completion", stats(data),
              f"{over} over one refresh period, {skipped} excluded")
    return 2 if incomplete else 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("serial", help="Already authorized USB ADB serial")
    parser.add_argument("--touch", action="store_true", help="Observe 12 seconds of moving touch reports")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", args.serial):
        parser.error("Use a USB device serial")
    if args.touch:
        print("Swipe continuously in a test app for 12 seconds.", flush=True)
    script = IDENTITY + (TOUCH if args.touch else "") + GFX
    result = subprocess.run(["adb", "-s", args.serial, "shell", "-T", "sh"],
                            input=script.encode(), capture_output=True, timeout=45)
    if result.returncode or result.stderr.strip():
        raise SystemExit("Incomplete read. Check J72t identity, Android readiness and ADB shell access.")
    raise SystemExit(report(result.stdout.decode(), args.touch))
